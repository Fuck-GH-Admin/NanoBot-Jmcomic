# 架构文档

## 项目概述

JMBot v3.0 是一个基于 NoneBot2 + jmcomic 的 QQ 机器人，专注于禁漫本子下载。用户通过 QQ 群聊或私聊发送 `/jm 本子号` 指令，机器人自动完成下载、PDF 转换、加密、发送全流程。

## 架构分层

```
┌──────────────────────────────────────────────────────┐
│                    Matcher 层                         │
│  matchers/common.py     指令解析（纯函数）             │
│  matchers/group_chat.py     群聊路由（优先级 10）      │
│  matchers/private_chat.py   私聊路由（优先级 1）       │
├──────────────────────────────────────────────────────┤
│                    Service 层                         │
│  book_service.py       下载/转换/加密编排              │
│  search_service.py     搜索 + 评分排序                 │
│  send_service.py       发送/重试/清理/搜索编排         │
│  permission_service.py 权限判断                        │
│  jm/downloader.py      jmcomic 下载 + 系列本 + 打包   │
│  jm/converter.py       ZIP→PDF + 加密                 │
│  jm/network.py         网络检测 + 代理切换             │
├──────────────────────────────────────────────────────┤
│                  Repository 层                        │
│  book_repo.py     文件系统抽象（路径策略统一）         │
├──────────────────────────────────────────────────────┤
│                    Utils 层                           │
│  string_utils.py  文本清洗/编辑距离/模糊匹配/评分      │
│  filename.py      发送文件名生成                       │
│  pdf_utils.py     ZIP→PDF 转换实现                    │
│  rate_limiter.py  用户冷却限流                         │
├──────────────────────────────────────────────────────┤
│                   Config 层                           │
│  config.py    YAML 加载 + watchdog 热更新              │
│  consts.py    常量（触发词/彩蛋/阈值/超时）            │
└──────────────────────────────────────────────────────┘
```

依赖方向严格自上而下：Matcher → Service → Repository/Utils → Config。Utils 层不反向依赖 Service 层（发送逻辑由 SendService 承担，不在 utils 中）。

## 模块职责

### Matcher 层 — 消息路由

| 模块 | 职责 |
|------|------|
| `matchers/common.py` | 纯函数：指令解析（`parse_jm_ids` / `parse_private_jm_ids` / `parse_search_keyword`）、帮助判断（`is_help_command` / `is_group_help_command`）、彩蛋判断（`is_bitter_lovebirds`）、帮助文本生成 |
| `matchers/group_chat.py` | 群聊处理，优先级 10，`block=False`。去 `[CQ:at]` 后匹配 `/jm`、`/jms`、苦命鸳鸯 |
| `matchers/private_chat.py` | 私聊处理，优先级 1，`block=True`，仅好友私聊。支持 `/jm`、`jm`、`下载本子`、`禁漫` 前缀 |

**群聊 VS 私聊差异：**

| 特性 | 群聊 | 私聊 |
|------|------|------|
| 触发格式 | 严格 `/jm 数字` | 多种前缀（`/jm`、`jm`、`下载本子`、`禁漫`） |
| 帮助指令 | `/jm 帮助` | `/jm 帮助`、`jm help`、`帮助`、`?` |
| 权限 | 群白/黑名单 + 用户黑名单 | 用户黑名单 |
| 彩蛋 | 支持 | 支持 |

### Service 层 — 业务逻辑

#### BookService（`services/book_service.py`）

核心编排服务，协调 JmDownloader / PDFConverter / PDFEncryptor。

**`process_download(ids, progress, on_result)` 流程：**

```
输入 ID 列表
    │
    ├─ 环境检查（jmcomic + option.yml）
    ├─ 输入去重（保持顺序）
    ├─ 发送"处理中"进度消息
    ├─ 并发下载（Semaphore(3)）
    │   └─ 每个 ID：
    │       ├─ JmDownloader.download_album()
    │       │   ├─ 本地查重 → 已存在则跳过下载
    │       │   ├─ jmcomic 下载 → 章节文件夹
    │       │   ├─ 系列本检测 → 收集关联 ID
    │       │   └─ 打包 ZIP
    │       ├─ 文件校验（<10KB 视为无效）
    │       ├─ PDFConverter.convert_zip()（ZIP→PDF）
    │       ├─ PDFEncryptor.encrypt()（加密 + UUID 防指纹）
    │       └─ on_result 回调（成功/失败均触发，流式发送）
    │
    └─ 返回汇总结果列表
```

**回调机制：** `on_result` 在每个 TaskResult 产生时立即触发（包括失败结果），SendService 通过此回调实现"边下边发"。`progress` 用于发送进度文本。

#### SearchService（`services/search_service.py`）

搜索 + 评分排序：

1. `parse_query(keyword)` — 解析 `作者:` / `标签:` 前缀，返回 `(type, cleaned_keyword)`
2. `search(keyword, type)` — 调用 jmcomic API，按 `StringUtils.relevance_score` 评分排序，过滤低分，截断到 `search_max_results`
3. `format_results(keyword, results)` — 格式化为用户消息

#### SendService（`services/send_service.py`）

文件上传 + 重试 + 清理 + 搜索编排：

| 方法 | 职责 |
|------|------|
| `upload_file()` | 上传文件，失败重试最多 `UPLOAD_MAX_RETRIES` 次，超时按文件大小动态计算 |
| `send_progress()` | 发送文本进度消息，吞掉异常以免中断主流程 |
| `handle_search_and_send()` | 搜索编排：解析 → 调用 search_srv → 格式化发送 |
| `run_download_and_send()` | 执行下载 + 流式发送 + 清理（通过 `on_result` 回调） |
| `send_results_summary()` | 发送汇总：系列本关联提示 + 成功/失败统计 |
| `cleanup_result()` | 清理任务产生的临时文件（加密 PDF） |

文件名生成由 `utils/filename.build_send_filename()` 负责：`{album_id}_{safe_title}.pdf`，标题截断到 50 字符，仅保留字母数字中日文。

#### PermissionService（`services/permission_service.py`）

权限模型（统一从 `config_bot_base.yaml` 读取）：

- 超级用户：超越所有限制，永远放行
- 用户黑名单：永远拒绝（无论私聊群聊）
- 群白名单：空 = 放行所有群；非空 = 只放行列表内群
- 群黑名单：永远拒绝该群

不维护用户白名单（按设计：个人用户只维护黑名单）。

#### jm 子包

| 模块 | 职责 |
|------|------|
| `jm/downloader.py` | `JmDownloader` 封装 jmcomic 下载 + 系列本检测 + ZIP 打包；`JmOptionCache` 按 mtime 缓存 JmOption 实例 |
| `jm/converter.py` | `PDFConverter`（ZIP→PDF，委托 `utils/pdf_utils.py`）；`PDFEncryptor`（PyPDF2 加密 + 注入随机 UUID 元数据） |
| `jm/network.py` | `NetworkChecker`：启动时检测直连/代理连通性，下载失败时 `fallback_to_proxy()` 降级，线程安全切换 option.yml 代理配置 |

### Repository 层 — 文件抽象

`repositories/book_repo.py` 封装文件系统操作，路径策略统一由本模块决定：

| 方法 | 用途 |
|------|------|
| `get_all_books()` | 扫描书架目录所有 .zip/.pdf 文件（不递归 output） |
| `find_local_zip_by_id(id)` | 按 ID 段精确查找已存在的 ZIP（`_` 分隔避免误匹配） |
| `zip_save_path(name)` | 章节打包 ZIP 路径：`{books_dir}/{name}.zip` |
| `pdf_output_path(zip)` | PDF 输出路径：`{books_dir}/output/{stem}.pdf` |
| `encrypted_output_path(pdf)` | 加密 PDF 路径：`{books_dir}/output/enc_{uuid}_{name}.pdf` |

### Utils 层 — 工具函数

| 模块 | 功能 |
|------|------|
| `string_utils.py` | `clean_text` 文本清洗；`levenshtein_distance` 编辑距离；`fuzzy_match` 模糊匹配；`relevance_score` 相关性评分（0-100）；`topk_by_score` 评分排序；`sanitize_filename` 文件名清洗 |
| `filename.py` | `build_send_filename(result)` 生成安全发送文件名 |
| `pdf_utils.py` | `PDFUtils.convert_zip_to_pdf()` ZIP 解压 → Pillow resize + JPEG 压缩 → img2pdf 组装 |
| `rate_limiter.py` | `RateLimiter` 用户级冷却限流，冷却时长支持热更新 |

### Config 层 — 配置管理

`config.py` 的 `ConfigManager` 从 `config_bot_base.yaml` 加载配置，支持 watchdog 热更新：

```
ConfigManager
    ├── Config (pydantic BaseSettings) — 类型定义 + 默认值
    ├── load_config() — YAML 读取 + 类型容错转换
    ├── on_change(callback) — 注册热更新回调，返回取消函数
    ├── _start_watcher() — watchdog 文件监控
    └── __getattr__/__setattr__ — 代理内部 Config 对象
```

配置项：路径、加密密码、限流、API token、权限集合（超管/群白/群黑/用户黑）、网络（代理/启动检测）、搜索（最大结果/评分阈值）。

`consts.py` 集中所有常量：触发词、彩蛋 ID、文件大小阈值、并发数、超时、网络检测目标。

## 数据流

```
用户输入 /jm 350234
    │
    ▼
matchers/group_chat.py → parse_jm_ids() 提取 ID
    │
    ├─ rate_limiter.check() 限流检查
    ├─ send_srv.send_progress("正在调度...")
    │
    ▼
send_srv.run_download_and_send()
    │  注册 on_result 回调 = send_and_clean
    ▼
book_srv.process_download(ids, progress, on_result)
    │
    ├─ check_env() 环境检查
    ├─ 去重 → asyncio.gather(Semaphore(3))
    │   └─ 每个 ID:
    │       ├─ JmDownloader.download_album()        [线程池]
    │       │   ├─ 本地查重 → 跳过或下载
    │       │   ├─ jmcomic 下载 → 章节目录
    │       │   ├─ 系列本检测 (album.episode_list)
    │       │   └─ 打包 ZIP
    │       ├─ 文件校验 (>10KB?)
    │       ├─ PDFConverter.convert_zip()           [线程池]
    │       ├─ PDFEncryptor.encrypt()               [线程池]
    │       └─ on_result(tr) → send_and_clean()     [流式发送]
    │           ├─ send_srv.upload_file()            [IO, 重试2次]
    │           └─ send_srv.cleanup_result()         [清理临时]
    │
    └─ send_srv.send_results_summary()              [系列本提示 + 统计]
```

## 关键设计决策

### 1. 标准 NoneBot2 布局

插件代码在 `plugins/chatbot/` 目录，通过 `pyproject.toml` 的 `[tool.nonebot] plugin_dirs = ["plugins"]` 加载。`bot.py` 调用 `nonebot.load_from_toml("pyproject.toml")`。

### 2. 流式处理 + 回调驱动

每个本子独立处理（下载→转换→加密→发送），通过 `on_result` 回调实现"边下边发"。`Semaphore(3)` 控制并发，避免资源耗尽。成功和失败结果均触发回调。

### 3. 单例工厂 + 配置热更新

```
services/__init__.py
    _book_srv = BookService()        # 模块级单例
    _perm_srv = PermissionService()
    ...
    get_book_srv() → _book_srv       # 工厂函数，便于测试替换

    plugin_config.on_change(_book_srv.refresh_paths)  # 路径热更新
```

`search_srv` / `perm_srv` / `send_srv` 每次调用时读 `plugin_config`，无需刷新。`book_srv` 持有路径和下载器实例，需在配置变更时 `refresh_paths()`。

### 4. 网络降级策略

- 启动时检测一次直连/代理连通性，设置初始模式并写入 `option.yml`
- 下载失败时 `NetworkChecker.fallback_to_proxy()` 切换到代理，`JmOptionCache.invalidate()` 后重试一次
- 不再每次下载都 ping（避免浪费）

### 5. 去重策略

- **输入去重**：`list(dict.fromkeys(ids))` 保持顺序
- **系列本去重**：排除已在请求列表中的 ID
- **本地去重**：下载前 `find_local_zip_by_id()` 检查已有 ZIP

### 6. 安全性

- PDF 统一加密（密码可配置，默认 `114514`）
- 注入随机 UUID 元数据，防指纹追踪
- 配置文件（`.env` / `config_bot_base.yaml` / `option.yml`）被 gitignore

## 依赖关系

```
bot.py
  └─ nonebot.load_from_toml("pyproject.toml")
       └─ plugins.chatbot (__init__.py)
            ├─ config.py → pyyaml, pydantic, watchdog
            ├─ api.py → fastapi, services
            ├─ matchers/
            │   ├─ common.py → consts, config
            │   ├─ group_chat.py → services, utils.rate_limiter, common
            │   └─ private_chat.py → services, utils.rate_limiter, common
            ├─ services/
            │   ├─ __init__.py → 单例 + 工厂 + 热更新注册
            │   ├─ book_service.py → jm/downloader, jm/converter, jm/network, repositories
            │   ├─ search_service.py → jm/downloader (JmOptionCache), utils.string_utils
            │   ├─ send_service.py → utils.filename, utils.string_utils, consts
            │   ├─ permission_service.py → config
            │   └─ jm/
            │       ├─ downloader.py → repositories, jmcomic
            │       ├─ converter.py → utils.pdf_utils, PyPDF2
            │       └─ network.py → requests, yaml, config, consts
            ├─ repositories/book_repo.py → config
            └─ utils/
                ├─ string_utils.py → (无外部依赖)
                ├─ filename.py → consts, models, string_utils
                ├─ pdf_utils.py → Pillow, img2pdf
                └─ rate_limiter.py → config
```

## 并发模型

```
主协程 (asyncio)
  └─ asyncio.gather(*tasks)
       └─ Semaphore(3)
            └─ process_one(id)
                 ├─ run_in_executor → JmDownloader.download_album   [线程池]
                 ├─ run_in_executor → PDFConverter.convert_zip      [线程池]
                 ├─ run_in_executor → PDFEncryptor.encrypt          [线程池]
                 └─ on_result → send_srv.upload_file                [asyncio IO]
                      └─ bot.call_api("upload_group_file", ...)    [重试2次]
```

所有 CPU 密集型操作（jmcomic 下载、图片处理、PDF 加密）通过 `run_in_executor` 委托到线程池，避免阻塞事件循环。文件上传是 asyncio IO，不阻塞。

## 测试架构

```
tests/
├── conftest.py                  # 独立临时目录 + 测试配置 + 单例重置
├── test_config.py               # 配置加载/热更新/类型转换/回调
├── test_models.py               # TaskResult / SearchResult
├── test_string_utils.py         # 清洗/编辑距离/模糊匹配/评分/topk
├── test_filename.py             # 文件名生成/截断/清洗
├── test_book_repo.py            # 路径生成/本地查找
├── test_book_service.py         # 编排/回调/降级/去重/校验
├── test_search_service.py       # 解析/搜索/排序/格式化
├── test_send_service.py         # 上传/重试/清理/汇总
├── test_permission_service.py   # 超管/黑白名单
├── test_converter.py            # PDF 转换/加密
├── test_downloader.py           # 下载/系列本/打包/查重
├── test_network.py              # 启动检测/代理切换/option.yml 更新
├── test_matchers_common.py      # 指令解析/帮助判断/彩蛋
└── test_api.py                  # REST API 鉴权/端点
```

测试策略：
- **纯逻辑层**（string_utils / filename / matchers_common）：直接测试，无外部依赖
- **文件系统层**（book_repo）：依赖临时目录，每次测试独立文件环境
- **配置层**（config）：依赖临时 YAML 文件，测试热加载和回调
- **服务层**（book_service / search_service / send_service）：patch jmcomic / PDFUtils / Bot API，验证流程正确性
- **网络层**（network）：patch requests 和 plugin_config，验证模式切换和 option.yml 写入
