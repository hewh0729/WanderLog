# WanderLog

WanderLog 是一个基于 Python、Streamlit 和 SQLite 的个人旅行记录应用。你可以上传旅行照片，在世界地球和中国城市地图上查看旅行足迹，规划每日行程，收藏目的地及统计旅行消费。

## 本地运行

使用 Python 3.11。克隆仓库后，在项目目录运行：

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py --server.address 127.0.0.1
```

在浏览器打开 [WanderLog](http://127.0.0.1:8501) 并注册本地账号。应用会自动创建 SQLite 数据库 `wanderlog.db`。账号、旅行记录和用户上传的照片保存在本机数据库中。

## 地图数据和第三方资源

- 一级行政区名称来自 [GeoNames](https://www.geonames.org/export/)。
- 世界地图来自 [Natural Earth](https://www.naturalearthdata.com/downloads/50m-cultural-vectors/)。
- 中国行政区边界来自 [DataV.GeoAtlas](https://datav.aliyun.com/portal/school/atlas/area_selector)。台湾县市边界来自[国土测绘中心开放数据](https://data.gov.tw/dataset/7442)，使用 [Geodata 镜像](https://geo.maderaojen.me/)。
- 地球交互使用 D3，许可证见 [D3-LICENSE](globe_assets/D3-LICENSE)。

## 功能验收

1. 注册账户，登录后进入「首页总览」。
2. 在「行程规划」新建行程并添加每日安排，也可以导入 Markdown 或纯文本行程。打开行程后可创建关联的旅行记录。
3. 在「旅行日记」添加照片和地点，打开「旅行足迹」查看世界地图和中国城市地图上的记录。
4. 在「目的地收藏」新建并编辑收藏。在「消费统计」手动记账或导入文本，确认金额后保存，可将消费关联到旅行记录。
5. 重启应用并用原账号登录，确认日记、收藏、行程和消费仍可读取。

票据图片识别使用 macOS Vision 和系统 Swift 工具链。其他环境可手动录入消费。历史外币汇率需要连接 Frankfurter 服务。备份数据时，先停止应用，再复制项目目录中的 SQLite 数据库。

## 项目结构

- `app.py` 和 `auth.py` 负责页面入口与账户界面。
- `database.py` 负责 SQLite 数据和账号，`itinerary_store.py` 负责行程数据。
- `trips.py`、`itinerary.py` 和 `travel_extras.py` 提供日记、行程、收藏和消费界面。
- `footprints.py`、`china_footprints.py`、`geography.py` 和随仓库分发的地图资源用于地点选择及足迹展示。
