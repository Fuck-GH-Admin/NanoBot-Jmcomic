"""常量定义：触发词、彩蛋 ID、阈值等。

只保留 matchers / services 实际使用的常量，避免双份维护。
"""

# 私聊触发的下载前缀（按优先级排序），匹配时拼接为正则 alternation
# 与 private_chat.py 的 jm_pattern 共用
JM_TRIGGERS = ["/jm", "jm", "下载本子", "禁漫"]

# 帮助指令
HELP_TRIGGERS = ["帮助", "help", "?"]

# 搜索指令前缀
SEARCH_TRIGGERS = ["/jmsearch", "/jms"]

# 苦命鸳鸯彩蛋关键词与 ID
BITTER_LOVEBIRDS_KEYWORD = "苦命鸳鸯"
BITTER_LOVEBIRDS_IDS = ["350234", "350235"]

# 文件大小阈值：小于此值视为无效下载（字节）
MIN_VALID_FILE_SIZE = 10240

# 系列本关联 ID 显示上限
MAX_SERIES_DISPLAY = 50

# 发送重试次数（首次尝试 + N 次重试）
UPLOAD_MAX_RETRIES = 2

# 上传超时基准（秒）+ 每字节增量（按 50KB/s 计算）
UPLOAD_TIMEOUT_BASE = 30
UPLOAD_TIMEOUT_PER_BYTE = 1 / (50 * 1024)

# 文件名标题截断长度
FILENAME_TITLE_LIMIT = 50

# 下载/转换/加密超时（秒）
DOWNLOAD_TIMEOUT = 300
CONVERT_TIMEOUT = 300
ENCRYPT_TIMEOUT = 120

# 并发下载数上限
DOWNLOAD_CONCURRENCY = 3

# 网络检测连通性目标（按优先级）
NETWORK_TEST_URLS = [
    "https://www.cloudflare.com",
    "https://www.google.com",
    "https://www.baidu.com",
]
NETWORK_TEST_TIMEOUT = 3
