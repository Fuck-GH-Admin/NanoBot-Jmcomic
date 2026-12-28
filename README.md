# JMBot v3.0 - 禁漫下载 QQ 机器人

基于 [NoneBot2](https://github.com/nonebot/nonebot2) + [jmcomic](https://github.com/hect0x7/JMComic-Crawler-Python/) 的禁漫下载 QQ 机器人，使用 [LLOneBot](https://github.com/LLOneBot/LLOneBot) 作为 QQ 协议端。

## 功能

- **JM 下载**：`/jm 本子号` 下载禁漫本子，支持批量
- **系列本检测**：自动检测系列本并提供关联章节 ID（最多 50 个）
- **PDF 加密**：下载的本子自动转换为加密 PDF（密码默认 `114514`，可配置），注入随机 UUID 防指纹
- **搜索本子**：`/jmsearch` 或 `/jms` 关键词搜索，支持 `作者:xxx` / `标签:xxx` 前缀，按相关性评分排序
- **流式处理**：边下边转换边发，并发限制为 3，每个结果就绪后立即发送
- **文件校验**：小于 10KB 的文件视为无效，自动跳过
- **发送重试**：发送失败自动重试（默认首次 + 2 次重试），超时按文件大小动态计算
- **输入去重**：重复 ID 自动去重，保持顺序
- **防重复下载**：本地已存在的本子跳过下载
- **苦命鸳鸯彩蛋**：发送「苦命鸳鸯」自动下载特定本子
- **REST API**：HTTP 接口触发下载/搜索（Bearer Token 鉴权）
- **配置热更新**：修改 `config_bot_base.yaml` 自动生效，无需重启
- **网络降级**：启动时检测连通性，下载失败自动降级到代理

## 目录结构

```
Jmbot/
├── pyproject.toml                    # 项目元数据 + 依赖 + [tool.nonebot] 配置
├── bot.py                            # NoneBot2 启动入口
├── .env.example                      # NoneBot2 配置示例
├── option.yml.example                # jmcomic 下载配置示例
├── config_bot_base.yaml.example      # 机器人业务配置示例
├── ARCHITECTURE.md                   # 架构文档
├── tests/                            # 测试（207 个用例）
│   ├── conftest.py                   # 测试夹具（独立临时目录 + 单例重置）
│   ├── test_config.py                # 配置加载/热更新/类型转换
│   ├── test_models.py                # 数据模型
│   ├── test_string_utils.py          # 字符串工具/模糊匹配/评分
│   ├── test_filename.py              # 文件名生成
│   ├── test_book_repo.py             # 仓库层
│   ├── test_book_service.py          # 下载编排/回调/降级
│   ├── test_search_service.py        # 搜索/解析/排序
│   ├── test_send_service.py          # 发送/重试/清理
│   ├── test_permission_service.py    # 权限判断
│   ├── test_converter.py             # PDF 转换/加密
│   ├── test_downloader.py            # 下载器/系列本/打包
│   ├── test_network.py               # 网络检测/代理切换
│   ├── test_matchers_common.py       # 指令解析
│   └── test_api.py                   # REST API
└── plugins/
    └── chatbot/
        ├── __init__.py               # 插件入口：启动清理 + 网络检测 + 挂载 API
        ├── config.py                 # 配置管理（YAML + watchdog 热更新）
        ├── consts.py                 # 常量（触发词/彩蛋/阈值/超时）
        ├── models.py                 # TaskResult / SearchResult / ProgressCallback
        ├── api.py                    # REST API（Bearer Token 鉴权）
        ├── matchers/
        │   ├── common.py             # 共享：帮助文本 + 指令解析函数
        │   ├── group_chat.py         # 群聊处理器（优先级 10）
        │   └── private_chat.py       # 私聊处理器（优先级 1）
        ├── services/
        │   ├── __init__.py           # 单例工厂 + 配置热更新注册
        │   ├── book_service.py       # 下载/转换/加密编排
        │   ├── search_service.py     # 禁漫搜索 + 评分排序
        │   ├── permission_service.py # 权限（超管/黑白名单）
        │   ├── send_service.py       # 文件上传/重试/清理/搜索编排
        │   └── jm/
        │       ├── downloader.py     # jmcomic 下载 + 系列本检测 + ZIP 打包
        │       ├── converter.py      # ZIP→PDF 转换 + PDF 加密
        │       └── network.py        # 网络连通性检测 + 代理切换
        ├── repositories/
        │   └── book_repo.py          # 书籍文件仓储（路径策略统一）
        └── utils/
            ├── string_utils.py       # 文本清洗/编辑距离/模糊匹配/评分
            ├── filename.py           # 发送文件名生成
            ├── pdf_utils.py          # ZIP→PDF 转换实现（Pillow + img2pdf）
            └── rate_limiter.py       # 用户冷却限流
```

## 安装依赖

```bash
cd Jmbot
pip install -e ".[dev]"
```

依赖由 [pyproject.toml](pyproject.toml) 统一管理。

## 配置说明

**配置文件不会被 git 跟踪，需要手动创建。**

### 1. 复制示例配置

```bash
copy .env.example .env
copy option.yml.example option.yml
copy config_bot_base.yaml.example config_bot_base.yaml
```

### 2. 修改配置

#### .env（NoneBot2 配置）

```ini
SUPERUSERS=["你的QQ号"]
NICKNAME=["机器人昵称"]
DRIVER=~fastapi
HOST=127.0.0.1
PORT=8080
ONEBOT_V11_ACCESS_TOKEN="你的Token"
LOG_LEVEL=DEBUG
API_TIMEOUT=60.0
```

`.env` 的 `SUPERUSERS` 仅给 NoneBot 自身用。**业务权限统一在 `config_bot_base.yaml` 配置**。

#### option.yml（jmcomic 下载配置）

参见 [option.yml.example](option.yml.example)，主要配置 `dir_rule.base_dir`（原始下载目录）和代理。

#### config_bot_base.yaml（业务配置）

```yaml
# 路径（相对路径，部署到任何机器都能跑）
jm_download_dir: data/jm_temp
jm_option_path: option.yml
books_folder: data/books

# 加密密码
encrypt_password: "114514"

# 限流：用户冷却秒数
rate_limit_cooldown: 60

# REST API 鉴权 token（为空则禁用 /api/* 端点）
api_token: ""

# 权限
superusers: ["你的QQ号"]
group_whitelist: []     # 空 = 放行所有群
group_blacklist: []
user_blacklist: []

# 网络
proxy_url: "http://127.0.0.1:7890"
network_check_on_startup: true

# 搜索
search_max_results: 10
search_fuzzy_threshold: 30
```

## 使用方法

### 1. 启动机器人

```bash
cd Jmbot
python bot.py
```

### 2. 配置 LLOneBot

在 LLOneBot 中配置 WebSocket 反向客户端：
- URL：`ws://127.0.0.1:8080/onebot/v11/ws`
- Access Token：与 `.env` 中配置一致

### 3. 使用指令

**群聊：**
```
/jm 350234          # 下载单个本子
/jm 350234 350235   # 下载多个本子
/jm 帮助            # 查看帮助
/jmsearch 关键词     # 搜索本子
/jms 作者:作者名     # 按作者搜索
/jms 标签:标签名     # 按标签搜索
苦命鸳鸯            # 触发彩蛋
```

**私聊**（除上述外，还支持多种前缀）：
```
jm 350234
下载本子 350234
禁漫 350234
```

### 4. REST API（可选）

在 `config_bot_base.yaml` 设置 `api_token` 后启用：

```bash
# 下载
curl -X POST http://127.0.0.1:8080/api/jm/download \
  -H "Authorization: Bearer 你的token" \
  -H "Content-Type: application/json" \
  -d '{"ids": ["350234"]}'

# 搜索
curl "http://127.0.0.1:8080/api/jm/search?keyword=关键词" \
  -H "Authorization: Bearer 你的token"

# 状态
curl http://127.0.0.1:8080/api/jm/status \
  -H "Authorization: Bearer 你的token"
```

未配置 `api_token` 时，所有 `/api/*` 端点返回 404。

## 运行测试

```bash
cd Jmbot
python -m pytest tests/ -v
```

测试使用独立临时目录，不污染实际数据；每个用例前重置单例状态。

## 常见问题

### Q: WebSocket 连接 403 Forbidden
A: 检查 LLOneBot 的 Access Token 是否与 `.env` 中配置一致。

### Q: 下载失败
A: 检查 `option.yml` 中的代理配置和网络连通性。机器人启动时会自动检测网络，优先直连，失败则切换代理。下载失败时也会自动降级到代理重试一次。

### Q: 权限不生效
A: 业务权限以 `config_bot_base.yaml` 为准，不是 `.env` 的 `SUPERUSERS`。修改 yaml 后 watchdog 会自动热更新。

### Q: 发送失败
A: 文件名过长或包含特殊字符会导致 QQ 服务器拒绝上传。文件名会自动截断到 50 字符并过滤危险字符，发送失败会重试最多 2 次。

## License

[MIT + NO CLAUDE (MITNC-1.0)](LICENSE)
