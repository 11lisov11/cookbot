# Найди чашку

## ПК с Windows

Запускайте команды из корня ветки PR. Нужны Python 3.12 x64, Node 24, PowerShell и интернет для установки. Остановите прежний сервер перед повторным запуском на том же порту. Силовую часть отключите.

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt -r requirements-vision.txt
.venv/Scripts/python scripts/install_vision.py --sample
npm --prefix web ci
npm --prefix web run build
./scripts/vision_pc.ps1 -Sample
```

Откройте http://127.0.0.1:8767 в новом профиле браузера, оставьте локальный адрес. В панели камеры отправьте «Найди чашку» кнопкой с лупой. На фотографии с меткой ТЕСТ должна появиться одна рамка. Квадрат завершает поиск. Также доступны «Найди бутылку», «Найди яблоко» и рецепт Camera Inspection Demo. Рецепт возвращает одно наблюдение, PWA после него включает повторный поиск. Отсутствие результата, несколько кандидатов, обрезанная рамка, перекрытие распознанными объектами более 15% или уверенность ниже 55% исключают выбор единственной цели. Скрытый неизвестным предметом объект модель может пропустить или определить неверно. Никаких команд движения по кадру нет.

Закройте сервер через Ctrl+C. Подключите внешнюю камеру и выполните команды ниже. Скрипт использует локальную .venv при её наличии.

```powershell
./scripts/vision_pc.ps1 -List
./scripts/vision_pc.ps1
```

Выберите индекс из списка DirectShow. Закройте другие программы захвата, проверьте разрешение доступа к камере для классических приложений Windows. При потере камеры захват повторяется через 2 с. При смене индекса перезапустите с нужным устройством. Если драйвер завис в чтении, просроченный кадр отбрасывается, может потребоваться перезапуск процесса. Один процесс backend, один worker на устройство. По умолчанию 1280×720, переменные COOKBOT_CAMERA_WIDTH и COOKBOT_CAMERA_HEIGHT. Панель показывает фактическое разрешение. COOKBOT_ORIENTATION задаёт поворот по часовой стрелке 0/90/180/270.

## Камера и стол

```text
             USB UVC (неподвижно)
                    |
              вид сверху
        1-----------2    X вправо
        |    +      |    + контрольная точка
        |  предмет  |    Y вниз
        4-----------3
```

1. Захватите весь прямоугольник с запасом. Зафиксируйте фокус, зум и крепление. Измерьте ширину и глубину в мм, затем положение независимой метки от угла 1. Метки можно нанести бумажной лентой.
2. «Разметить стол» фиксирует кадр. Отметьте 1, 2, 3, 4, затем контрольную точку. Введите размеры и контрольные X/Y. Нажмите «Проверить». Повторите проверку линейкой у разных краёв. Предел 5 мм выбран для демонстрации. Точность физического захвата он не гарантирует.
3. При смещении камеры сразу сбросьте разметку кнопкой корзины. Автоопределения механического смещения нет. Перезапуск, новый сеанс камеры или изменение разрешения требуют новой ручной проверки. Файл data/table.json содержит матрицу, исходные точки, ошибки, ID, привязку к источнику, повороту и разрешению. POST /vision/table поддерживает также 4–32 точки выпуклого периметра и до 16 независимых проверок. Параметры видны в /docs.
4. Гомография устраняет перспективу плоскости. Для широкоугольного объектива сначала измерьте матрицу K и коэффициенты D через OpenCV calibrateCamera по серии снимков шахматной доски. COOKBOT_LENS_PATH указывает на JSON с полями size [ширина, высота], K (матрица 3×3), D (массив коэффициентов OpenCV). Коррекция выполняется перед поворотом. Без файла проверьте ошибки по краям, при систематическом отклонении не используйте X/Y.
5. X/Y показываются только внутри размеченной области. Это проекция центра рамки. Высота Z и точка захвата неизвестны. Преобразование в базу хранится отдельно в config/unoq_cnc.yaml (base_from_table пока null). Для него нужны парные измерения одних и тех же неподвижных точек в обеих системах и независимая проверка.

## Источники и модель

Приложение использует OpenCV DNN на CPU с BGR 416×416 и классами COCO 39, 41, 47. Сеть и тестовое фото скачиваются только явной командой в data/, сверяются по SHA-256 и не входят в Git или релиз.

- [YOLOX-Nano 0.1.1rc0](https://github.com/Megvii-BaseDetection/YOLOX/releases/tag/0.1.1rc0), SHA-256 `c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d`. [Код Apache-2.0](https://github.com/Megvii-BaseDetection/YOLOX/blob/main/LICENSE). Отдельная лицензия весов в релизе не указана. [Вопрос об условиях распространения](https://github.com/Megvii-BaseDetection/YOLOX/issues/1915) остаётся открытым для коммерческой поставки.
- [coffee.png, scikit-image 0.24.0](https://github.com/scikit-image/scikit-image/blob/v0.24.0/skimage/data/coffee.png), Pikolo Espresso Bar, SHA-256 `cc02f8ca188b167c775a7101b5d767d1e71792cf762c33d6fa15a4599b5a8de7`.

Без весов панель выдаёт weights_missing. Тестовый mock доступен без OpenCV. Обычные режимы mock, disabled и libcamera сохраняются. GET /camera/snapshot и /camera/stream используют тот же источник, что POST /ai/command. Поиск обрабатывается локально до AI. Возраст измерен от получения кадра приложением и не учитывает внутреннюю буферизацию вебки. PWA учитывает также время запроса. При потере ответа рамки исчезают по таймеру 1,5 с.

## Та же вебка на UNO Q

UNO Q выступает USB host. В единственный USB-C подключите питаемый хаб с USB-A для камеры и совместимым PD-входом. [Спецификация питания](https://docs.arduino.cc/tutorials/uno-q/power-specification) указывает запрос платы на 5 В / 3 А. По паспортам конкретных БП, кабеля и хаба проверьте доступный ток при 5 В после собственных потерь хаба и потребления камеры, измерьте напряжение под нагрузкой. Не соединяйте два хоста. Для [App Lab используйте Network Mode](https://github.com/arduino/app-bricks-examples/blob/main/inspirational/common/video-generic-object-detection/README.md) по Wi-Fi. USB к ПК сам по себе сеть не обеспечивает.

Скопируйте дерево с готовым web/dist. На Debian ARM64 нужны Python 3.11–3.13, venv, usbutils, v4l-utils. Выполните в среде и от имени пользователя будущего сервиса.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt -r requirements-vision.txt
python scripts/install_vision.py
v4l2-ctl --list-devices
ls -l /dev/v4l/by-id/
read -rp 'V4L2 capture device: ' COOKBOT_CAMERA_DEVICE
export COOKBOT_CAMERA_DEVICE
bash scripts/vision_linux.sh "$COOKBOT_CAMERA_DEVICE"
export COOKBOT_CAMERA=usb COOKBOT_MEGA_TRANSPORT=bridge_sim COOKBOT_MODE=simulator
python -m unoq_backend
```

Выбирайте Video Capture, исключите Metadata Capture. При отказе проверьте группу video, ACL и видимость устройства внутри контейнера. Остановите соседний захват App Lab. Через локальный адрес http://127.0.0.1:8000 или SSH-туннель проверьте изображение. Для ARM64 запишите после прогрева FPS и задержки по 100 запросам, проверьте нагрев и фактическую задержку по видимому таймеру на столе.

```bash
for i in {1..100}; do
  curl -fsS -H 'Content-Type: application/json' -d '{"command":"Найди чашку"}' http://127.0.0.1:8000/ai/command |
    python -c 'import json,sys; v=json.load(sys.stdin)["vision"]; print(v["frame"]["fps"],v["age_ms"],v["processing_ms"])'
done
```

## Замер на Windows

Во втором PowerShell после запуска `./scripts/vision_pc.ps1 -Device N` (N замените индексом из `-List`) подождите прогрева. Закройте прочие источники запросов. Выполните:

```powershell
$body = '{"command":"Найди чашку"}'
1..100 | ForEach-Object {
  $t = [Diagnostics.Stopwatch]::StartNew()
  $r = Invoke-RestMethod http://127.0.0.1:8767/ai/command -Method Post -ContentType 'application/json; charset=utf-8' -Body $body
  $v = $r.vision
  [pscustomobject]@{frame=$v.frame.frame_id; fps=$v.frame.fps; age_ms=$v.age_ms; inference_ms=$v.processing_ms; roundtrip_ms=$t.ElapsedMilliseconds}
} | Export-Csv -NoTypeInformation data/uvc.csv
```

Сравните частоту захвата и число разных кадров в секунду, медиану и 95-й процентиль возраста и анализа с замером ARM64 выше. Время полного запроса включает анализ, не прибавляйте его целиком к возрасту. При сравнении используйте одно разрешение, освещение и одинаковую разметку.

## Только наблюдения с ПК на UNO Q

Один сервер камеры на ПК, один сервер-приёмник и отдельный процесс передачи. Для автономной проверки запустите оба сервера на ПК из корня проекта после установки из первого раздела. В каждом окне активируйте то же окружение. Три разных значения (API приёмника, ключ передачи и ID сеанса) создайте командой `python -c "import secrets; print(secrets.token_hex(24))"` три раза. Передавайте их вне Git и журнала команд.

1. В первом PowerShell запустите `./scripts/vision_pc.ps1 -Sample` для фото или выберите UVC через `./scripts/vision_pc.ps1 -List` и `./scripts/vision_pc.ps1`. Калибровка и видео остаются на http://127.0.0.1:8767.
2. Во втором PowerShell запустите приёмник. Для эмуляции MCU достаточно requirements.txt и собранного web/dist. Используйте PowerShell 7.

```powershell
$env:COOKBOT_API_TOKEN = Read-Host 'API' -MaskInput
$env:COOKBOT_OBSERVATION_TOKEN = Read-Host 'Relay' -MaskInput
$env:COOKBOT_OBSERVATION_SESSION = Read-Host 'Session'
$env:COOKBOT_MODE='simulator'
$env:COOKBOT_MEGA_TRANSPORT='bridge_sim'
$env:COOKBOT_CAMERA='pc'
$env:COOKBOT_BIND='127.0.0.1'
$env:COOKBOT_PORT='8768'
.venv/Scripts/python -m unoq_backend
```

При переносе приёмника на Linux UNO Q замените только шаг 2. Скопируйте проект с web/dist, установите requirements.txt в venv, активируйте его. Камера всё ещё на ПК. На плате:

```bash
read -rsp 'API: ' COOKBOT_API_TOKEN
read -rsp 'Relay: ' COOKBOT_OBSERVATION_TOKEN
read -rp 'Session: ' COOKBOT_OBSERVATION_SESSION
export COOKBOT_API_TOKEN COOKBOT_OBSERVATION_TOKEN COOKBOT_OBSERVATION_SESSION
export COOKBOT_MODE=simulator COOKBOT_MEGA_TRANSPORT=bridge_sim COOKBOT_CAMERA=pc
export COOKBOT_BIND=127.0.0.1 COOKBOT_PORT=8000
python -m unoq_backend
```

На ПК держите открытым отдельный туннель `ssh -N -L 8768:127.0.0.1:8000 arduino@HOST` с адресом платы вместо HOST. Токены не передавайте по незащищённой сети.

3. В третьем PowerShell введите те же три значения. Если на локальном сервере камеры задан свой API-ключ, укажите его отдельно в COOKBOT_API_TOKEN отправителя.

```powershell
$env:RECEIVER_API_TOKEN = Read-Host 'API' -MaskInput
$env:COOKBOT_OBSERVATION_TOKEN = Read-Host 'Relay' -MaskInput
$env:COOKBOT_OBSERVATION_SESSION = Read-Host 'Session'
.venv/Scripts/python scripts/send_observations.py http://127.0.0.1:8768 --local http://127.0.0.1:8767
```

4. Откройте http://127.0.0.1:8768, задайте этот же Backend URL и только ключ API приёмника. По очереди отправьте «Найди чашку», «Найди бутылку», «Найди яблоко». Рецепт Camera Inspection Demo использует текущий поиск (по умолчанию чашку), API принимает `POST /recipes/camera_inspection_demo/run?label=apple`. На контрольной фотографии есть только чашка. Для сцены с тремя классами используйте `python -m pytest tests/test_relay_http.py` с зависимостями dev и vision.

### Передача и отказ

GET /vision/detections делает один проход. POST /vision/inbox требует X-CookBot-Token и X-Observation-Token. В режиме pc принимается только v2. В пакете ID сеанса передачи, ID сеанса камеры, номер и время кадра, возраст, признак теста, ID калибровки или null, одноразовый nonce, статус каждого класса и только однозначные объекты. Изображений нет. Вне pc сохранён приём v1 для диагностики. GET /vision/inbox с двумя заголовками возвращает свежий пакет без nonce или null.

Общий срок 1500 мс с момента чтения камерой на ПК. Передатчик учитывает возраст с анализом и накладные расходы локального HTTP, затем получает одноразовый код. Приёмник прибавляет время от выдачи кода до чтения результата по своим монотонным часам. Для верхней оценки ответ на запрос кода учитывается с запасом. Синхронизация часов не нужна. Браузер прибавляет время запроса за вычетом анализа этого запроса. Утеря кадра, пустой результат или истечение срока не запускают имитацию. Перезапуск камеры отменяет разметку. После обрыва новые кадры уходят автоматически, прежний пакет не повторяется. Ошибки авторизации и формата требуют исправления конфигурации. После перезапуска серверов со сбросом нумерации смените ID сеанса на обеих сторонах. Остановите процессы Ctrl+C. Для возврата к симуляции запустите `python -m unoq_backend` в чистом терминале без COOKBOT_* и .env.
