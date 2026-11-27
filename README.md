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
