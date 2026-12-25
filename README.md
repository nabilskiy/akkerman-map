# Akkerman Historical Atlas (early prototype)

Изометрическая карта Белгорода-Днестровского: крепость по аэрофото и OpenStreetMap, маршрут конки 1905–1930.

**v0.5:** стены, башни, дворы и ров — [`data/fortress.geojson`](data/fortress.geojson). Рельсы конки — [`data/horse_tram.geojson`](data/horse_tram.geojson). На карте видны Днестровский лиман и берег. На изометрии кнопка «Конка» пускает схематичный вагон по рельсам. На виде сверху можно наложить генеральный план.

## Быстрый старт

```bash
pip3 install -r tools/requirements.txt
python3 tools/run.py
```

Откройте карту в браузере (нужен локальный сервер — иначе `file://` блокирует загрузку тайлов):

```bash
cd /Users/oleksandr/akkerman/app
python3 -m http.server 8765
```

Затем: [http://localhost:8765/](http://localhost:8765/)

После пересборки карты скопируйте обновлённые тайлы и JSON из `output/` в `app/output/`.

Публикация в интернет идёт через GitHub Pages: workflow [`.github/workflows/pages.yml`](.github/workflows/pages.yml) выкладывает содержимое `app/`. После пуша в `main` карта открывается по адресу `https://<owner>.github.io/<repo>/`.

## Что внутри

| Путь | Назначение |
|------|------------|
| `app/` | Готовый сайт: viewer, тайлы, подписи |
| `tools/fetch_osm.py` | Выгрузка OSM: город, лиман, крепость |
| `tools/build_fortress_geojson.py` | Контур крепости → GeoJSON |
| `tools/build_tram_geojson.py` | Маршрут конки → GeoJSON |
| `tools/fortress_geom.py` | Чтение контура крепости |
| `tools/render_iso.py` | Изометрия → PNG |
| `tools/export_tram_iso.py` | Маршрут конки → пиксели изометрии |
| `tools/render_topdown.py` | Вид сверху → PNG |
| `tools/georef_genplan.py` | Привязка скана генплана |
| `data/fortress.geojson` | Стены, башни, дворы, ров |
| `data/horse_tram.geojson` | Маршрут конки |
| `data/genplan_control_points.json` | Опорные точки генплана |
| `output/akkerman-modern.png` | Исходная летняя изометрия для нарезки тайлов |
| `output/akkerman-modern.json` | Привязка пикселей изометрии |
| `app/output/horse_tram_iso.json` | Маршрут конки в пикселях изометрии |
| `app/output/akkerman-topdown.png` | Вид сверху |
| `app/output/genplan-overlay.png` | Генплан, привязанный к виду сверху |
| `app/index.html` | Просмотр (OpenSeadragon) |
| `app/horse_tram.js` | Схематичная конка поверх изометрии |
| `docs/SOURCES.md` | Источники |

## Источники

Город и улицы конки — **OpenStreetMap**. Крепость сверена с аэрофото. Названия дворов — Красножон. Подробности: [`docs/SOURCES.md`](docs/SOURCES.md).

Данные карты © [OpenStreetMap](https://www.openstreetmap.org/copyright) contributors.
