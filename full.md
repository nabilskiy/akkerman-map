Я бы рассматривал этот проект не просто как городской сайт или туристическую карту, а как **интерактивный исторический атлас Аккермана — Белгорода-Днестровского**, в котором можно путешествовать не только по территории города, но и сквозь 2 500 лет его истории.

Идея очень интересная: человек открывает карту современного Белгорода-Днестровского, приближает её, видит улицы, здания, крепость, исторические объекты, а затем переключает исторические эпохи и буквально наблюдает, как менялся город.

Например:

- Античная Тира — греческое поселение.
- Римский и позднеантичный периоды.
- Византийский период.
- Средневековый Белгород.
- Генуэзский и молдавский периоды.
- Османский Аккерман.
- Бессарабский период.
- Российская империя.
- Румынский период.
- Советский Белгород-Днестровский.
- Современный город.

При этом важно не смешивать историческую достоверность с художественной реконструкцией. Для каждого объекта можно показывать источник, дату, степень достоверности и реконструкцию, если оригинальное сооружение не сохранилось.

## **1. Как я вижу сам продукт**

[Foros Imperiales: la historia y el mapa de Roma en 3D](https://images.openai.com/static-rsc-4/PMsGD_rIt-SKe3IZTNCX_4FHvRNVn5YAXEVktkZ2BRaocqa5lpqHE610w-4A69QbpJ29SFaun8JINXUpco1WOtk7FEX0hVC6UgWvFSf6gXj_eD5SZkgR91edUjGyYlI1DbTCO2z-0tHWunqtFeje-591bBJDuBfqCschMtFm_Ns?purpose=inline)

[The Formation of the Greek Polis (City-State)](https://images.openai.com/static-rsc-4/7FEcz2e1_O2z36m5UuAKqa85biZQN2EHNZz1JP6lhAN8d5u5ec-Am8FCAzen0UXEvpo0HP-fnDv2jJYt7wshEMIhN9IxUBgR8jCtc-tHoEUbxk8uy7I1YmTRYhqCa2ximFKASjaU5r1HzIyDbUp8gofhQ8vP8DGduC3AaDYIP4E?purpose=inline)

17

Я бы заложил четыре основных режима:

**1. Современный город**

- Карта OpenStreetMap.
- Современные улицы, здания, площади.
- 2D и 3D отображение.
- Исторические объекты поверх современной карты.

**2. Историческая карта**

- Границы города в разные эпохи.
- Исторические улицы и районы.
- Расположение крепостных сооружений.
- Изменение береговой линии и территории.
- Исторические здания и археологические объекты.

**3. 3D-реконструкция**

- Воссозданные здания.
- Крепости и городские стены.
- Исторические кварталы.
- Порты и поселения.
- Возможность приблизить отдельный объект и осмотреть его.

**4. Временная шкала**

Внизу экрана находится Timeline. Пользователь перемещает ползунок между эпохами, а карта меняет своё содержание.

Например, при выборе периода Тиры:

- современные здания скрываются или становятся полупрозрачными;
- появляются исторические границы поселения;
- отображаются реконструированные сооружения;
- на карте появляются точки археологических находок.

Это может стать главной особенностью проекта.

## **2. Технологический стек**

Я бы не стал делать обычный сайт на WordPress или конструкторе. Здесь нужна полноценная web application с географическими данными, 3D-движком, временной шкалой и собственной базой исторических объектов.

Мой рекомендуемый стек:

## **Рекомендуемая архитектура**

[Next.js Logo Vector Free Download | Logowik](https://images.openai.com/static-rsc-4/mUgR9EQlKOc0ZIpOnhYZhazJ_YVofBYxjwNAr2HRG48-5wFR7xu-bUB-hKVXhSf_lZgjCMNUuw8TQiIDYJEFKZScc0e7fU_GLJLrhPVR5FPYMjNMTFDySkF2UEyM8_bIHu6rKHeNhicN21gYi0dN-xuySfa7tZTocg14sJoQVMo?purpose=inline)

**Frontend — Next.js + React + TypeScript**

Интерфейс, страницы, SEO, компоненты, маршрутизация.

[GitHub - maplibre/maplibre-native: MapLibre Native - Interactive vector tile maps for iOS, Android and other platforms. · GitHub](https://images.openai.com/static-rsc-4/l5yGsKjZu4Fmpo8fhsbG-wJa6eHbYmr6FlXWfx_HjhnYX4BQZq8mauxIp2SsouVJZcMr-ANYi_ijQKRlTY_iyex6tLxA4eWFdvV8w40fai3e5enX34mhfYfhy9U4SfHEoeqHQchU-WxJVSBmIbDhmWGlXNyBciLv5FShxhUDLmE?purpose=inline)

**Map engine — MapLibre GL JS**

Интерактивная карта, 2D/2.5D, здания, слои, геоданные.

[File:Three.js Icon.svg - Wikimedia Commons](https://images.openai.com/static-rsc-4/3IQ7cPoSs10rkMSCB3er-YlNWWbl3LzvXfkGX6c4ZDarZ335jEMbAON39Hnr6x0vW-6VZHQ_esvzvDjcDI8f17iipgDSluY3-EeahXYnSydnVv3gF4f8Z-ZVDvqF0mq1qafNP1eljVkuJVYGxiBXSqCqfCH803tHVG8ChnIW57M?purpose=inline)

**3D — Three.js**

Исторические модели, здания, реконструкции, анимации.

[Homepage | DAO Systems Latino América](https://images.openai.com/static-rsc-4/S5rfUWpdahNrwuWj5WLrEglYfYQvGIihldTZtMXN3rhPAz_mzayK7AxRC9-_byOkD6dL65Y3EHx7iVS75PihiX34gaj0l8Dg2MOftoc5qTVT_Yie_nrO0ZAKPUEmmZ0hNjxtiqFUvnpqbHXBoJrQDmWvrpzzPSZUtb2UU8KpMPw?purpose=inline)

**Database — PostgreSQL + PostGIS**

Исторические объекты, координаты, границы поселений, геометрия.

[Vercel: Qué es, cómo funciona y para qué sirve en Vibe Coding](https://images.openai.com/static-rsc-4/aK3jlgb5koW8jvp9csdHApJIyRVc7aIX0rGbUfl1r9wb0KL55TAHB71QfhKpLr9GNeYQdC_B-MBye4IOKTJhH_gCEoYBCeA29ZRUVe_V3yW0wmgIhOtq2Pcjnytlmxl7ngmFU8NKi2N7g4kqGGHoVlZkXMiwo3gqsWgztUr7TYw?purpose=inline)

**Backend — Supabase**

База данных, API, авторизация, хранение изображений.

[File:OpenStreetMap U.S. logo.svg - Wikimedia Commons](https://images.openai.com/static-rsc-4/6ZyerZN9mPIk0awk_Dj6yzt2E9zrEaztf9o3CQi7qBVA-jyQwa0TSPXMt-9sZxPbCrvvz2FA0Mlt4QDV0pSqBRSCxQyO0s-GYjFwRd9XkCXhlud7x1aww5uf6pu74shZPS-cjFrYFuuD7kUVWl0e3sYt6oSwUdYeT2qEO2M4B78?purpose=inline)

**Geodata — OpenStreetMap**

Современная географическая основа города.

[@blender.org on Bluesky](https://images.openai.com/static-rsc-4/r3HBGUjAUBuD0nEX2O3dXZRZcI2Qd5XMVarmZMw3W5_rz2TmQSIgpd1NbJMlraSZiINRP7Eu5ZXAqKd0aQRFcSkvO_39aIT1pqTJjbWyBtkuwvuKAGKsCOvEl9DtGmrFgM9e1WZr_hXieXu3jUcI77pG_U9m_aRhg3PlR9f9PvQ?purpose=inline)

**3D production — Blender**

Создание и экспорт исторических моделей в GLB/glTF.

### **Почему именно MapLibre?**

Это один из главных выборов проекта.

[MapLibre GL JS — документация](https://maplibre.org/maplibre-gl-js/docs/?utm_source=chatgpt.com)

MapLibre позволяет:

- Загружать карту OpenStreetMap.
- Показывать векторные карты.
- Наклонять и вращать карту.
- Показывать здания в 3D.
- Добавлять собственные GeoJSON-слои.
- Размещать 3D-модели через Three.js.
- Менять стили карты и отображение объектов.

У MapLibre есть GPU-ускоренный рендеринг, поддержка 3D terrain, зданий и пользовательских 3D-слоёв.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://maplibre.org\&sz=32)

MapLibre+2



Это хороший вариант для интерактивного исторического атласа, где основное взаимодействие происходит непосредственно с картой.

### **А нужен ли CesiumJS?**

Есть ещё один серьёзный кандидат — CesiumJS.

[CesiumJS — официальный сайт](https://cesium.com/platform/cesiumjs?utm_source=chatgpt.com)

[GitHub - Geodan/pg2b3dm: Tool for creating 3D Tiles from PostGIS geometries](https://images.openai.com/static-rsc-4/DOWZi8kF1FHDH8QOsBlynOCdMDCA0aX1bTBwG5jojxzWn0Iz6y-r247c2VTtbl4LbhInk18WATZShnW8q5Ch7I15PagPCfQn6gTMkknB5lVkrudAwxdq28fYiRft6-OOWH2tKZjxG3xvCA2xhjz1nwEx-0QMCoEpyon0T72F8xA?purpose=inline)

[virtualcitySYSTEMS](https://images.openai.com/static-rsc-4/aoVSYv7bpI1mPqgrl-5GMSivdenSmjEQfF-zSqFuWvFPBrz9VwdBrn5l5GGHwKTT30X0zVEvzJIDs0qyULNn4NfK_0lzVbAqHd9TP82ZD7ojX50VsrUOvAT_-JWucW-Qf5jc9D8PxIzwYoQyel660qiPs9WkmjxKDH_O1G0tO6A?purpose=inline)

15

Cesium особенно хорош, если понадобится:

- Полноценный 3D-город.
- Высокодетализированные реконструкции.
- Большие 3D-модели.
- Фотограмметрия.
- Объекты в формате 3D Tiles.
- Переключение между 2D, 2.5D и 3D-глобусом.

Он поддерживает glTF, 3D Tiles, геопривязанные модели и динамические временные данные.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://cesium.com\&sz=32)

Cesium+2



**Моя рекомендация:** для первой версии использовать MapLibre GL JS + Three.js. CesiumJS пока не добавлять. Если впоследствии появятся большие детализированные реконструкции целых кварталов и города, можно отдельно рассмотреть переход на Cesium или интеграцию отдельной 3D-сцены.

Не стоит одновременно подключать два движка на старте: это усложнит архитектуру и работу с камерой, координатами и слоями.

## **3. Карта и OpenStreetMap**

Здесь есть важный нюанс.

OpenStreetMap — это не историческая карта. Она представляет современную географическую основу, на которую мы будем накладывать собственные исторические данные.

[Білгород-Дністровський, м-б 1:11 000. Затока, м-б 1:30 000. План міста](https://images.openai.com/static-rsc-4/mnDzExeqTw-XBKqqMwVqGPgqAm7n-zWCKaEXQ0knbdMEWyYdDWZ_R_F5qPGuyxwYEcYLLJ6WdkUUcJ54hteXPE4EoCFUZDGfMSsQ8mBrjumZQfIQVZfJE2RNAv84w4luibGfN2ON-C8r-Xkt_OpRPt1dak6dw32vOeZqRKxMPM8?purpose=inline)

[File:Akkerman-fortress-aerial-2 (cropped).jpg - Wikimedia Commons](https://images.openai.com/static-rsc-4/lqt3pDn7LyHBDDZm-mwxZUsw93GPcBv4v0V6ZaGXyRAvdm7V8o1haI1eP4qspfZiG_wJk5J2nB2HMwjDoEUJ5ORSgi7sOuoO5RZF4gLONOHLnSRy0V83gf9olgQ1Lnoh_qoDBZn7NfbehcEqqLXTkJFBZBr8k1Mxu3e4BIzHj1U?purpose=inline)

[Akkerman: Maps gallery](https://images.openai.com/static-rsc-4/jdLNFx0mN13cvhWE9yHQTGwq2HQMiCuFsrCNE3HmT-zIkPscSLEpT4QO0D-IVTeE0LYZSYLg7queh_5-C46hI20FHtRW2NVkIcRUCuiUQivSDCfGSjBj-sybKwgCNc57RnZ8vZLGJ58-_xe95PhAOiPDZ1s3RW-wyvNVmB_d3CU?purpose=inline)

13

Я предлагаю использовать три уровня геоданных:

| Уровень           | Что содержит                                       |
| ----------------- | -------------------------------------------------- |
| Modern map        | Современные улицы, здания, дороги, реки            |
| Historical layers | Исторические границы, улицы, поселения, сооружения |
| 3D reconstruction | Модели зданий, крепости, кварталов, портов         |

Технически:

- OpenStreetMap — исходная географическая основа.
- MapLibre — отображение карты.
- GeoJSON — исторические границы, точки, линии и полигоны.
- PostGIS — хранение и географические запросы.
- GLB/glTF — трёхмерные модели.
- Three.js — визуализация моделей поверх карты.

**Важное замечание по лицензированию:** OpenStreetMap использует ODbL. Нужно сохранять атрибуцию OpenStreetMap и учитывать условия распространения производных баз данных. Публичные стандартные OSM tile-серверы не следует рассматривать как бесплатную инфраструктуру для высоконагруженного коммерческого проекта. Лучше предусмотреть отдельного провайдера векторных тайлов или собственную инфраструктуру. [OpenStreetMap Copyright and License](https://www.openstreetmap.org/copyright?utm_source=chatgpt.com).

## **4. Backend и структура базы данных**

Я бы не начинал с отдельного Node.js / NestJS сервера. На данном этапе он не нужен.

**Supabase + PostgreSQL + PostGIS** даст практически всё необходимое:

- Хранение исторических объектов.
- Географические координаты.
- API для получения объектов по области карты.
- Пользователи и авторизация.
- Хранение фотографий, документов и 3D-файлов.
- Разграничение доступа для администратора и редакторов.

Официальная документация: [Supabase](https://supabase.com/docs?utm_source=chatgpt.com).

### **Предлагаемая структура данных**

Я бы сразу заложил следующие сущности.

| Таблица              | Назначение                          |
| -------------------- | ----------------------------------- |
| historical_periods   | Исторические эпохи                  |
| historical_places    | Исторические места и объекты        |
| historical_features  | Исторические улицы, границы, районы |
| reconstructions      | 3D-реконструкции                    |
| media                | Фотографии, карты, документы        |
| sources              | Источники информации                |
| events               | Исторические события                |
| archaeological_sites | Археологические объекты             |
| users                | Пользователи и редакторы            |

Пример того, как должен выглядеть исторический объект:

**Исторический объект**

Пример структуры

**Название:** Тира — античное поселение

**Период:** Античность

**Географические данные:** координаты / Polygon

**Тип объекта:** Археологическое поселение

**Описание:** Историческая справка.

**Исторический период:** приблизительные начальная и конечная даты.

**Медиа:** фотографии раскопок, архивные карты, реконструкции.

**3D-модель:** необязательная ссылка на GLB-файл.

**Источники:** публикации, археологические исследования, музейные материалы.

**Достоверность:** подтверждённый объект / вероятная локализация / гипотеза.

Очень важно предусмотреть несколько вариантов геометрии:

- Point — конкретное место.
- LineString — улица, стена, маршрут.
- Polygon — поселение, район, территория крепости.
- MultiPolygon — сложные исторические территории.

Для датировки я бы использовал отрицательные числа для дат до нашей эры. Например, -500 означает 500 год до н. э., а 2026 — 2026 год н. э. В интерфейсе даты форматируются в привычном виде.

### **Как организовать исторические эпохи**

Не нужно делать отдельную карту для каждой эпохи.

Лучше иметь одну географическую систему координат и динамически включать и отключать слои в зависимости от выбранного периода.

Например:

**Пример работы Timeline**

**Тира**

VI век до н. э.

# **-500 г.**

Античное греческое поселение

Тира

Средние века

Сегодня

НазадСледующая эпоха

Это только демонстрация интерфейса. В настоящей системе Timeline будет фильтровать реальные исторические объекты, а не просто менять подпись.

Также стоит предусмотреть режим сравнения: современная карта слева, историческая справа, либо ползунок, который открывает современную и историческую картографию на одной территории.

## **5. Какой интерфейс я предлагаю**

Я бы делал не классический сайт с меню сверху и длинными статьями, а полноценное картографическое приложение.

[STUDIO PHA5E](https://images.openai.com/static-rsc-4/tQnlbH1mzylL3bzSjViuUGPJejpMVZ2iJ0n-0ZmMbftLmKwhhb4vyGcyf0zQN8vnr7_7j3P07i4qWvD4IJxyqQ5Rn5u-hjWkfiOEuFa7oQVRA3srJ9qGwYF1BiiMEdQVeangtzOxwEJ8q8siG-rJXJp5wulueWbITwQbQb4XlN8?purpose=inline)

[Ingrad — Dprofile](https://images.openai.com/static-rsc-4/HevEY_T4e7r0Eobv7PdqwZzx9VP4DgBkcW9zuVvVCwdEbQwnEOGcx_YWJ-ViMmsCamCeLEMSThLmkhVtXiu1jVY3metqFiTwMKlN8jOzWhWsnRq2JsQUtrR4wkWk8idaa5ElTOaZr77HxE8e3pjDVc7nmtW0CTMeHsbbrFZyxXE?purpose=inline)

[WTFisReal — Interactive History Map](https://images.openai.com/static-rsc-4/VSp_O1w7-53IletvQ2QPbBuLUfIOm2vDw8YeHGEgJdXFUhS1K0cfaW-cpJCkeZwawwa-soubE6VSTkI1ryN0jL3F-PFKzdPAykuwhSJmTGGiQWmEdpP5S3BHqx88ClmxVMgMrkKxbeAJR_jRvVkbF50Na6xZpKveIF7ozYaKiGs?purpose=inline)

21

### **Основной экран**

## **AKKERMAN / ATLAS**

Historical explorer

INTERACTIVE HISTORY OF THE CITY

**Белгород-Днестровский**

[Одеса-Аккерманська фортеця-Шабо-Курортне 4 дні/3 ночі  - Туристичне Агентство "Патріот" - Тури по Україні](https://images.openai.com/static-rsc-4/wwgQa6R8TLTy_CFP9i5Evwy8FQCXtwX1IPs7EvOpzQflHUe8X4leVRYiB93q9Zc6pV1p0z9lo9EOE2hE-Q6hXnzgpPk_Rmu7XK8Pcd0gusqiZOpJt7a2YPbUR65Jn82P7CPjjp663njlNbViH1YW0vJdS7SIMBln6HN6DsM4lSo?purpose=inline)

[patriot.zt.ua](https://patriot.zt.ua/ua/tour/kurortnesummer2021.html?utm_source=chatgpt.com)

**Выбранная эпоха: Античная Тира**

Пример расположения исторического поселения

**2D / 3D**

**Слои**

**Эпохи**

**ИСТОРИЧЕСКАЯ ШКАЛА**

Тира

Аккерман

Сегодня

Примерная концепция компоновки, не готовый дизайн карты.

Я бы предусмотрел следующие элементы:

1. **Левая панель:** поиск объектов, эпохи, категории, фильтры.
2. **Центр:** интерактивная карта на всю доступную площадь.
3. **Правая панель:** карточка выбранного исторического объекта.
4. **Нижняя часть:** временная шкала.
5. **Верхняя панель:** название проекта, поиск, переключение режимов.

При выборе объекта открывается подробная карточка:

- Название.
- Историческое описание.
- Период существования.
- Фотографии.
- Архивные документы.
- Источники.
- 3D-реконструкция, если имеется.
- Кнопка «Посмотреть на карте».

## **6. Как собирать исторический материал**

Это отдельная важная часть проекта. Необходимо будет создавать собственную базу знаний.

Я бы разделил материалы на четыре категории:

- **Исторические документы:** архивные карты, летописи, старые фотографии.
- **Археология:** раскопки, найденные артефакты, расположение археологических объектов.
- **Картография:** старые планы города, границы, береговые линии.
- **Реконструкции:** модели, созданные на основании исторических исследований.

Для каждого объекта обязательно хранить источник и степень достоверности.

Например, если мы не знаем точное расположение античной улицы, нельзя рисовать её как установленный исторический факт. Можно показать приблизительную локализацию с соответствующей пометкой.

Это будет отличать проект от обычного туристического сайта.

## **7. Как развивать проект по этапам**

Я бы не пытался сразу сделать реконструкцию всего города за 2 500 лет. Это дорогая и трудоёмкая часть. Сначала необходимо построить технологическую основу.

1. **Этап 1. Базовая карта города**
   - Современная карта OpenStreetMap.
   - Переключение 2D/3D.
   - Наклон и вращение.
   - Современные здания.
   - Поиск и выбор объектов.
   - Адаптивный интерфейс.
2. **Этап 2. Историческая система**
   - Создание эпох.
   - Timeline.
   - Исторические точки и полигоны.
   - Переключение исторических слоёв.
   - Карточки объектов и источники.
3. **Этап 3. 3D-реконструкции**
   - Первая модель Аккерманской крепости.
   - Размещение моделей по географическим координатам.
   - Реконструкция отдельных исторических зданий.
   - Анимация появления и исчезновения исторических объектов.
4. **Этап 4. Историческая база**
   - Архивные фотографии.
   - Старые карты.
   - Археологические находки.
   - Исторические события.
   - Связи между объектами и эпохами.
5. **Этап 5. Административная панель**
   - Добавление объектов.
   - Загрузка фотографий и документов.
   - Управление историческими периодами.
   - Добавление GeoJSON.
   - Загрузка и привязка 3D-моделей.
   - Модерация и проверка источников.

### **Откуда брать 3D-модели**

Для начала стоит использовать Blender и GLB/glTF.

Можно будет постепенно создавать собственные модели:

- Аккерманской крепости в разные исторические периоды.
- Античных сооружений Тиры.
- Исторических кварталов.
- Средневековых оборонительных сооружений.
- Старых зданий города.

Модели должны иметь географическую привязку и историческую датировку.

Для больших реконструированных территорий в перспективе можно использовать 3D Tiles, которые позволяют загружать детализированные сцены частями, а не загружать всю геометрию сразу.&#x20;

[image](https://www.google.com/s2/favicons?domain=https://github.com\&sz=32)

GitHub+1



## **8. Стартовый промпт для Grok Build / Cursor**

Я подготовил промпт так, чтобы IDE сначала создала архитектуру и работоспособный базовый продукт, а не пыталась сразу сгенерировать огромную историческую энциклопедию.

Важный принцип: на первом этапе нужно получить качественную интерактивную карту, а историческое наполнение подключать постепенно.

Готовый промпт для стартового проекта

Я не смог достоверно прочитать внутреннюю реализацию страницы `/dnipro/` через браузерный просмотр, поэтому не буду приписывать ей конкретный технологический стек. Ниже архитектура, которую я рекомендую именно для твоей задачи, с учётом референса.

# AKKERMAN HISTORICAL ATLAS

## Initial Project Development Prompt

You are a senior full-stack developer and geospatial application architect.

Your task is to build the foundation of an interactive historical atlas of Bilhorod-Dnistrovskyi (Akkerman, ancient Tyras), Ukraine.

The project is a modern web application that combines interactive mapping, 2D/3D visualization, historical data, archaeological information, and 3D historical reconstructions.

The main concept is to allow users to explore the city geographically and historically, starting from its ancient Greek origins approximately 2,500 years ago and continuing through all major historical periods to the present day.

The visual and interaction concept should be inspired by modern immersive interactive city maps, but the application must have its own identity and design.

## 1. TECHNOLOGY STACK

Frontend:

- Next.js (App Router)
- React
- TypeScript
- Tailwind CSS
- shadcn/ui
- Lucide icons

Mapping:

- MapLibre GL JS
- OpenStreetMap geographic data
- Vector map tiles
- GeoJSON historical layers
- MapLibre 3D building extrusion
- MapLibre terrain support where suitable

3D:

- Three.js
- GLTFLoader
- GLB/glTF models
- Geographic positioning of 3D models
- Support for custom 3D map layers

Backend:

- Supabase
- PostgreSQL
- PostGIS extension
- Supabase Storage
- Supabase Auth
- Supabase API

Development:

- npm
- ESLint
- Prettier
- Git

Architecture must allow future integration of CesiumJS and 3D Tiles if the project requires more advanced city-scale reconstructions.

Do not implement CesiumJS in the initial version.

## 2. PROJECT STRUCTURE

Create a modular and scalable architecture.

Suggested structure:

src/\
app/\
page.tsx\
map/\
history/\
objects/\
about/\
admin/

components/\
layout/\
map/\
timeline/\
historical/\
objects/\
ui/

features/\
map/\
historical-periods/\
historical-objects/\
reconstructions/\
media/\
search/

lib/\
supabase/\
map/\
geo/\
utils/

hooks/\
types/\
config/

public/\
models/\
images/\
icons/\
textures/

The architecture should separate map rendering, historical data management, UI components, and backend integration.

## 3. MAIN APPLICATION

Create a full-screen interactive historical map application.

The main screen should consist of:

- Main navigation/header.
- Full-screen interactive map.
- Left sidebar with search, historical periods, and filters.
- Right sidebar for selected historical object details.
- Bottom historical timeline.
- Map controls for zoom, rotation, pitch, and 2D/3D switching.

The map should be the primary element of the application.

Avoid making this look like a conventional corporate website or dashboard.

The experience should feel like an interactive digital historical atlas.

## 4. MAP IMPLEMENTATION

Use MapLibre GL JS.

The initial map should focus on Bilhorod-Dnistrovskyi, Ukraine.

Use the verified geographic center of the city.

Implement:

- OpenStreetMap-based map style.
- Smooth zoom and pan.
- Map rotation.
- Camera pitch.
- 2D / 3D view switching.
- 3D building extrusion where building height data exists.
- Historical markers.
- GeoJSON polygon and line layers.
- Interactive map objects.
- Custom map styling.
- Layer visibility controls.

Keep map attribution visible.

Do not depend on the public OpenStreetMap raster tile servers as production infrastructure. Use an appropriate vector tile provider or a configurable tile source.

All map sources and styles must be configurable.

## 5. HISTORICAL TIMELINE

Create an interactive historical timeline at the bottom of the screen.

The timeline should support the following initial historical periods:

1. Ancient Tyras — Greek settlement.
2. Roman and Late Antiquity.
3. Byzantine period.
4. Medieval Bilhorod.
5. Genoese and Moldavian periods.
6. Ottoman Akkerman.
7. Bessarabian period.
8. Russian Empire period.
9. Romanian period.
10. Soviet period.
11. Modern Bilhorod-Dnistrovskyi.

These are initial organizational categories, not a claim that every period has a fully established chronology or separate city-state history.

Each period should have:

- Unique ID.
- Name.
- Description.
- Start year.
- End year.
- Display order.
- Cover image.
- Historical background color or visual theme.

Use negative years for BCE dates.

When a user selects a period, update the map layers and visible historical objects according to their date ranges.

Do not invent historical geographical data.

## 6. HISTORICAL MAP LAYERS

Support the following types of geographical objects:

- Historical settlements.
- City boundaries.
- Districts.
- Streets.
- Defensive walls.
- Towers.
- Gates.
- Fortresses.
- Ports.
- Archaeological sites.
- Historical buildings.
- Important locations.
- Historical routes.

Use GeoJSON and PostGIS-compatible geometries.

Every geographical object must support:

- Point.
- LineString.
- Polygon.
- MultiPolygon.

Objects must be filtered by their historical validity dates.

Support uncertainty in historical boundaries and locations.

## 7. HISTORICAL OBJECT DETAILS

When users click a historical object, open a detailed information panel.

The panel should contain:

- Object name.
- Historical period.
- Short description.
- Detailed historical information.
- Approximate or confirmed date.
- Photographs.
- Historical documents.
- References and sources.
- Archaeological information.
- Related historical events.
- Related objects.
- Available 3D reconstruction.

Support multiple images and documents per object.

Every historical statement must be traceable to its source.

## 8. 3D RECONSTRUCTION SYSTEM

Prepare the application architecture for displaying georeferenced 3D models.

Use Three.js and GLB/glTF.

The system must support:

- Loading 3D models.
- Positioning models using geographic coordinates.
- Model rotation.
- Model scaling.
- Model visibility.
- Model opacity.
- Historical period association.
- Model metadata.

Models must be placed at their correct geographical locations.

Prepare a reusable component/service for displaying historical buildings and architectural reconstructions on the map.

Do not create fake historical reconstructions.

Initially, use placeholder model assets only where necessary, clearly marked as placeholders.

## 9. DATABASE

Prepare the Supabase database integration.

Initial entities:

historical_periods\
historical_places\
historical_features\
historical_events\
archaeological_sites\
reconstructions\
media\
sources

Historical objects must support:

- UUID.
- Name.
- Slug.
- Description.
- Historical period ID.
- Start year.
- End year.
- Object type.
- Geographic coordinates or geometry.
- Main image.
- Source references.
- Confidence level.
- Publication status.

Use PostGIS for spatial data.

Design database relationships carefully.

Create SQL migrations for the initial database structure.

Add indexes for geographic queries and frequently filtered historical fields.

Do not put historical content directly into frontend components.

## 10. DESIGN SYSTEM

Create a premium visual identity.

Design direction:

- Dark, elegant interface.
- Historical atlas aesthetic.
- Muted stone, parchment, bronze, and dark blue tones.
- Clean typography.
- Subtle animations.
- Minimal interface elements.
- High-quality map presentation.
- Large immersive map area.

The interface should prioritize readability and exploration.

Do not overcrowd the screen.

Use responsive layouts for desktop, tablet, and mobile.

Desktop should receive the most attention initially.

## 11. INITIAL DEMONSTRATION DATA

Create a small amount of clearly identified demonstration data.

Include:

- Modern city map.
- Akkerman Fortress as an important geographical object.
- Tyras as an ancient historical location.
- A few historical points of interest.
- Example historical timeline entries.

Do not invent exact historical building locations, historical boundaries, or archaeological discoveries.

Where accurate information is not available, use clearly labeled illustrative placeholders.

## 12. DEVELOPMENT PHASES

Phase 1:

- Initialize the project.
- Install and configure dependencies.
- Create the main layout.
- Integrate MapLibre.
- Display the city map.
- Implement map controls.
- Implement 2D/3D switching.
- Create the timeline interface.
- Add basic historical markers.

Phase 2:

- Connect Supabase.
- Create database migrations.
- Load historical objects dynamically.
- Implement period filtering.
- Implement object detail panels.

Phase 3:

- Add Three.js integration.
- Load GLB models.
- Implement geographic model positioning.
- Add historical reconstruction layers.

Phase 4:

- Build the administration interface.
- Add historical content management.
- Add media management.
- Add source management.
- Add GeoJSON import.

## 13. IMPORTANT DEVELOPMENT RULES

- Use TypeScript throughout the project.
- Use reusable components.
- Keep business logic separate from presentation.
- Avoid unnecessary dependencies.
- Do not implement features that are not required for the current phase.
- Do not use hardcoded historical content as a substitute for database architecture.
- Optimize map rendering.
- Implement proper loading and error states.
- Make the map responsive.
- Keep all API keys and secrets outside the frontend.
- Never expose Supabase service role keys in client code.
- Document important architectural decisions.

## 14. FIRST TASK

Start by analyzing the architecture and creating Phase 1.

Do not attempt to implement the entire historical atlas immediately.

First deliver a working application with:

1. A polished full-screen map interface.
2. An interactive MapLibre map centered on Bilhorod-Dnistrovskyi.
3. Working zoom, rotation, pitch, and 2D/3D controls.
4. A left sidebar with historical period navigation.
5. A right information panel for selected objects.
6. A functional bottom timeline.
7. A configurable historical map layer system.
8. A few clearly labeled demonstration objects.

The application must run locally.

After implementation, provide:

- Project structure.
- Installed dependencies.
- Environment variables required.
- Database setup instructions.
- Local development instructions.
- List of completed features.
- List of features reserved for subsequent phases.

Prioritize a clean, scalable foundation over feature quantity.

The ultimate goal is to create a detailed interactive historical digital twin of Akkerman / Bilhorod-Dnistrovskyi, allowing people to explore approximately 2,500 years of the city's history through geography, historical documentation, and 3D reconstruction.

## **9. Ещё одна важная рекомендация**

Я бы с самого начала предусмотрел, что проект может стать не только картой, но и полноценным историческим порталом.

Например, впоследствии можно добавить:

- Исторические экскурсии по городу.
- Маршруты по археологическим объектам.
- Виртуальные экскурсии по крепости.
- Сравнение старых и современных фотографий одной улицы.
- Восстановление утраченных зданий.
- Исторические события с привязкой ко времени и месту.
- Интерактивные рассказы о конкретных людях и событиях.

И отдельно — возможность участия историков, краеведов и археологов в наполнении базы.

**Мой главный совет:** сначала сделай очень качественную карту с работающим Timeline и возможностью переключать исторические слои. Это фундамент всего продукта. Не начинай с создания десятков 3D-моделей.

В качестве первого реального демонстрационного сценария я бы выбрал переключение между современной картой города, территорией античной Тиры и реконструкцией Аккерманской крепости. Так уже на раннем этапе будет понятно, каким уникальным может стать проект.