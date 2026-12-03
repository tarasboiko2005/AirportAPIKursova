# Розгортання на сервері

Інструкція для Ubuntu 24.04 (x86_64, мало пам'яті: близько 1 ГБ RAM), де **вже працює Nginx з іншим
сайтом** і сертифікатом Let's Encrypt. Ми додаємо поруч два нові сайти й нічого в існуючому не
змінюємо:

| Адреса | Що там | Як працює |
| --- | --- | --- |
| `https://api.<домен>` | API (FastAPI) | Nginx → `127.0.0.1:8000` → контейнер `api` |
| `https://app.<домен>` | сайт (React, лише статика) | Nginx віддає файли з `/var/www/airport-app` |

```
Інтернет ──► Nginx (80/443, на хості) ──► 127.0.0.1:8000 ──► контейнер api ──► postgres, redis
                 │                                            (Docker, без відкритих портів)
                 └──► /var/www/airport-app  (зібраний сайт, його збирають на своєму комп'ютері)
```

Команди бувають двох видів. Блоки з позначкою **PowerShell** виконуються на твоєму комп'ютері,
блоки з позначкою **сервер** виконуються в сеансі `ssh` на сервері. У файлах репозиторія домен не
вписано: у конфігах Nginx стоять змінні `${API_DOMAIN}` і `${APP_DOMAIN}`, а ти підставляєш свій
домен змінними середовища (крок 0).

Не вставляй вміст `backend/.env` у чати, скриншоти й коміти: там паролі та ключі.

---

## Крок 0. Змінні й підключення

**PowerShell** (на своєму комп'ютері):

```powershell
$server = "<IP або ім'я сервера>"
$user   = "ubuntu"
$domain = "<твій домен, без api. і app.>"

ssh $user@$server        # далі всі команди з позначкою "сервер" виконуються тут
```

**сервер** (на початку кожного нового сеансу `ssh`):

```bash
export DOMAIN="<твій домен, без api. і app.>"
export API_DOMAIN="api.$DOMAIN"
export APP_DOMAIN="app.$DOMAIN"
```

### DNS

Перед сертифікатами для `api.<домен>` і `app.<домен>` мають існувати A-записи, що вказують на IP
сервера. З комп'ютера:

**PowerShell**

```powershell
Resolve-DnsName "api.$domain" -Type A
Resolve-DnsName "app.$domain" -Type A
```

Обидві відповіді повинні містити IP сервера. Якщо ні, сертифікат не видадуть: Let's Encrypt не
знайде сайт.

---

## Крок 1. Swap 2 ГБ (до запуску контейнерів)

Сервер має близько 1 ГБ пам'яті, а PostgreSQL, Redis, API і збірка образу разом можуть її
перевищити. Без swap ядро в такому разі просто вбиває процеси (OOM killer). Swap це файл на диску,
який ядро використовує як «повільну пам'ять» у критичну хвилину. Робимо це **до** першого запуску
контейнерів.

**сервер**

```bash
free -h                       # зараз Swap: 0B
sudo fallocate -l 2G /swapfile
sudo chmod 600 /swapfile      # лише root: у swap потрапляє вміст пам'яті, зокрема паролі
sudo mkswap /swapfile
sudo swapon /swapfile
echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
free -h                       # тепер Swap: 2.0Gi
swapon --show
```

Запис у `/etc/fstab` потрібен, щоб swap вмикався і після перезавантаження. Перевір: `grep swapfile
/etc/fstab` має показати один рядок (не додавай його двічі).

---

## Крок 2. Docker

Ставимо Docker із репозиторіїв Ubuntu (не з офіційного сайту Docker): так простіше й оновлюється
разом із системою.

**сервер**

```bash
sudo apt update
sudo apt install -y docker.io docker-compose-v2 git curl gettext-base
sudo usermod -aG docker ubuntu
```

`gettext-base` дає програму `envsubst`, якою ми підставимо домен у шаблони Nginx. Група `docker`
дозволяє запускати `docker` без `sudo`, але вона діє лише в нових сеансах, тому **вийди й зайди
знову**:

```bash
exit
```

**PowerShell**

```powershell
ssh $user@$server
```

**сервер** (не забудь знову виконати `export` з кроку 0)

```bash
docker --version
docker compose version
docker run --rm hello-world    # перевірка, що Docker працює без sudo
```

---

## Крок 3. Страховка для існуючого Nginx

Існуючий сайт лабораторної лежить у `/etc/nginx/sites-enabled/` окремим файлом. Ми його **не
чіпаємо**: нові сайти це окремі файли `api.conf` і `app.conf`. Перед будь-якими змінами робимо
копію, а після кожної зміни перевіряємо конфіг командою `nginx -t`, і лише потім перезавантажуємо.

**сервер**

```bash
sudo cp -a /etc/nginx /etc/nginx.bak-$(date +%F)
ls /etc/nginx.bak-*          # копія є
sudo nginx -t                # зараз усе має бути: syntax is ok / test is successful
```

Правило на весь час: `sudo nginx -t && sudo systemctl reload nginx`. Якщо `nginx -t` скаржиться,
`reload` не виконується, і працюючий Nginx із лабораторною продовжує працювати зі старим конфігом.

---

## Крок 4. Хуки certbot: окремий крок ДО нових сертифікатів

Це найважливіший підготовчий крок: без нього оновлення нових сертифікатів зламається.

> **Уже виконано, якщо хуки перенесено вручну.** Якщо ти вже переніс хуки лабораторного
> сертифіката в його файл `renewal/<сертифікат лабораторної>.conf` як `pre_hook`/`post_hook` і
> прибрав глобальні скрипти, виконувати цей крок удруге не треба: перейди до кроку 5. Це легко
> перевірити, і дві команди нижче мають показати саме такий стан:
>
> ```bash
> ls -l /etc/letsencrypt/renewal-hooks/pre/ /etc/letsencrypt/renewal-hooks/post/
> sudo grep -E "authenticator|pre_hook|post_hook" /etc/letsencrypt/renewal/<сертифікат лабораторної>.conf
> ```
>
> У `pre/` і `post/` не повинно бути скриптів зупинки й запуску Nginx, а в `.conf` лабораторної
> мають стояти `authenticator = standalone`, `pre_hook` і `post_hook`. Якщо так, залишилося лише
> переконатися, що `sudo certbot renew --dry-run` проходить (пункт 5 нижче). Якщо щось із цього не
> збігається, виконай крок повністю.

### Що відбувається зараз і чому це проблема

Сертифікат лабораторної отримано методом **standalone**. Це означає, що certbot сам піднімає
тимчасовий мінівебсервер на порту 80 і на ньому проходить перевірку Let's Encrypt. Порт 80 зайнятий
Nginx, тому перед оновленням Nginx треба зупинити, а після оновлення запустити. Це зроблено хуками
(скриптами), які certbot виконує до й після оновлення:

```
/etc/letsencrypt/renewal-hooks/pre/stop-nginx.sh     # перед оновленням
/etc/letsencrypt/renewal-hooks/post/start-nginx.sh   # після оновлення
```

Скрипти з папок `renewal-hooks/pre|post|deploy` є **глобальними**: certbot запускає їх при
оновленні **будь-якого** сертифіката, а не лише лабораторного. Нові сертифікати ми видаємо методом
`--nginx`, якому Nginx, навпаки, потрібен **працюючим**: certbot через нього віддає файл-перевірку.
Тож коли підійде час оновлювати `api.` або `app.`, глобальний `stop-nginx.sh` зупинить Nginx, і
перевірка не пройде (а ще на цей час «лягли б» усі сайти).

### Що робимо

Хуки мають належати лише сертифікату лабораторної. Для цього їх переносять із глобальних папок у
файл налаштувань цього сертифіката як `pre_hook` і `post_hook`: certbot запускає їх тільки коли
оновлює саме його.

**1. Подивись, що є.** Скрипти й налаштування лабораторного сертифіката:

```bash
ls -l /etc/letsencrypt/renewal-hooks/*/
sudo cat /etc/letsencrypt/renewal-hooks/pre/stop-nginx.sh
sudo cat /etc/letsencrypt/renewal-hooks/post/start-nginx.sh
sudo ls /etc/letsencrypt/renewal/
sudo cat /etc/letsencrypt/renewal/<сертифікат лабораторної>.conf
```

У `.conf` лабораторної має бути `authenticator = standalone`, а хуків там ще немає.

**2. Зроби копію всього certbot** (там лежать закриті ключі, тому доступ лише для root):

```bash
sudo sh -c 'umask 077; tar czf /root/letsencrypt-backup-$(date +%F).tar.gz /etc/letsencrypt'
sudo ls -l /root/letsencrypt-backup-*.tar.gz
```

**3. Додай хуки в налаштування лабораторного сертифіката.**

```bash
sudo nano /etc/letsencrypt/renewal/<сертифікат лабораторної>.conf
```

У секцію `[renewalparams]` (під уже наявними рядками, наприклад `authenticator = standalone`) додай
два рядки. Значення це **та сама команда, що всередині скриптів** із кроку 1. Якщо скрипти це
звичайні `systemctl stop nginx` і `systemctl start nginx`, то так:

```ini
pre_hook = systemctl stop nginx
post_hook = systemctl start nginx
```

Якщо в скриптах щось складніше, перенеси самі скрипти в папку поза `renewal-hooks` і вкажи шлях:

```bash
sudo mkdir -p /usr/local/sbin
sudo cp /etc/letsencrypt/renewal-hooks/pre/stop-nginx.sh  /usr/local/sbin/lab-stop-nginx.sh
sudo cp /etc/letsencrypt/renewal-hooks/post/start-nginx.sh /usr/local/sbin/lab-start-nginx.sh
```

```ini
pre_hook = /usr/local/sbin/lab-stop-nginx.sh
post_hook = /usr/local/sbin/lab-start-nginx.sh
```

**4. Прибери глобальні скрипти.** Не видаляємо, а переносимо в резервну папку:

```bash
sudo mkdir -p /root/old-certbot-hooks
sudo mv /etc/letsencrypt/renewal-hooks/pre/stop-nginx.sh   /root/old-certbot-hooks/
sudo mv /etc/letsencrypt/renewal-hooks/post/start-nginx.sh /root/old-certbot-hooks/
ls -l /etc/letsencrypt/renewal-hooks/*/     # у pre/ і post/ не має лишитися скриптів зупинки
```

**5. Перевір.**

```bash
sudo certbot renew --dry-run
```

`--dry-run` це «репетиція»: certbot проходить усі кроки оновлення на тестовому сервері Let's
Encrypt, але нічого не змінює. У виводі має бути рядок про запуск `pre-hook`/`post-hook` для
лабораторного сертифіката й підсумок `Congratulations, all simulated renewals succeeded`. **Увага:**
хуки в репетиції теж виконуються, тож Nginx на кілька секунд зупиниться й лабораторний сайт
ненадовго буде недоступний; роби це в спокійний час. Якщо Nginx після цього не стартував, запусти
його: `sudo systemctl start nginx`.

Лише коли репетиція пройшла успішно, переходь далі.

---

## Крок 5. Код і `backend/.env` на сервері

**сервер**

```bash
git clone https://github.com/tarasboiko2005/AirportAPIKursova.git ~/airport
cd ~/airport
```

(Якщо репозиторій приватний, потрібен ключ доступу GitHub; для публічного достатньо команди вище.)

Файл `backend/.env` створюєш **сам на сервері**, у git його немає (він у `.gitignore`). Візьми за
основу шаблон із плейсхолдерами:

```bash
cp deploy/production.env.example backend/.env
chmod 600 backend/.env            # читати може лише власник
openssl rand -hex 24              # згенерує пароль для бази: лише літери й цифри
nano backend/.env
```

Заміни всі `<...>`:

- `POSTGRES_PASSWORD`: пароль із команди вище (без спецсимволів: він потрапляє в адресу
  підключення до бази);
- `CORS_ORIGINS`, `PAYMENT_SUCCESS_URL`, `PAYMENT_CANCEL_URL`: `https://app.<твій домен>`;
- `STRIPE_SECRET_KEY`: лише **тестовий** ключ `sk_test_...` (з живим ключем API не запуститься);
- `GEMINI_API_KEY`: ключ асистента або порожньо (тоді чат скаже, що асистент вимкнений).

---

## Крок 6. Запуск контейнерів

**сервер**

```bash
cd ~/airport
./deploy/deploy.sh
```

Якщо система скаржиться на права, виконай `chmod +x deploy/deploy.sh`. Скрипт:

1. бере хеш коміту `git rev-parse --short HEAD` і передає його контейнеру: в образі немає `.git`,
   а `/version` має показувати реальний коміт;
2. запускає `docker compose -f deploy/docker-compose.prod.yml --env-file backend/.env up -d --build`;
3. чекає до 60 с, поки `http://127.0.0.1:8000/health/ready` відповість `ok`;
4. перевіряє `/version`: `git_commit` не має бути `unknown` і має збігатися з комітом.

Перша збірка образу на такому слабкому сервері триває кілька хвилин, це нормально. У кінці має
бути `Deployed <хеш> successfully.`

Перевір, що пам'ять тримається в межах, а порти не відкриті назовні:

```bash
docker stats --no-stream           # MEM USAGE / LIMIT у межах 256 МБ, 64 МБ, 256 МБ
free -h
docker ps --format '{{.Names}}  {{.Ports}}'    # api: 127.0.0.1:8000->8000; postgres і redis без портів
```

Створи ключ для сайту (його показують **один раз**, збережи):

```bash
docker compose -f deploy/docker-compose.prod.yml --env-file backend/.env \
  exec api python -m airport.cli create-key web
```

Приклади даних (необов'язково, безпечно повторювати):

```bash
docker compose -f deploy/docker-compose.prod.yml --env-file backend/.env \
  exec api python -m airport.cli seed
```

### Чому саме так (для захисту)

- **`127.0.0.1:8000:8000`.** API на хості слухає лише петлю (loopback): ззовні до нього не
  дістатися, тільки через Nginx на цій самій машині. PostgreSQL і Redis не публікують портів
  взагалі: до них мають доступ лише контейнери в мережі compose.
- **`--proxy-headers --forwarded-allow-ips='*'`.** Nginx передає справжню адресу клієнта й схему
  (`http`/`https`) у заголовках `X-Forwarded-For`/`X-Forwarded-Proto`. uvicorn вірить цим заголовкам
  лише від «довірених» адрес. Контейнер бачить запит не з `127.0.0.1`, а з адреси шлюзу мережі Docker
  (наприклад `172.19.0.1`), тому перелік довірених адрес довелося б вгадувати, і ми ставимо `*`. Це
  безпечно, бо порт опубліковано лише на `127.0.0.1`: підробити заголовок міг би тільки той, хто вже
  має доступ до цього сервера. А щоб клієнт не підсунув свою адресу першою в списку, Nginx
  **замінює** `X-Forwarded-For` (`$remote_addr`), а не дописує до нього.
- **Один воркер uvicorn.** Одного процесу вистачає для такого навантаження, а кожен додатковий
  займає десятки мегабайтів. Фонова задача, що закриває прострочені замовлення, теж запускається
  по одній на воркер.
- **`mem_limit`.** Ліміти пам'яті контейнерів (PostgreSQL 256 МБ, Redis 64 МБ, API 256 МБ) не дають
  одному сервісу з'їсти всю пам'ять і «убити» сусідів та Nginx лабораторної.

---

## Крок 7. Nginx: нові сайти `api.conf` і `app.conf`

Шаблони лежать у `deploy/nginx/`. Підставляємо домен через `envsubst`, вказавши **лише наші дві
змінні**: тоді змінні самого Nginx (`$host`, `$remote_addr` тощо) лишаються на місці.

**сервер**

```bash
cd ~/airport
sudo mkdir -p /var/www/airport-app

envsubst '${API_DOMAIN} ${APP_DOMAIN}' < deploy/nginx/api.conf.template | sudo tee /etc/nginx/sites-available/api.conf >/dev/null
envsubst '${API_DOMAIN} ${APP_DOMAIN}' < deploy/nginx/app.conf.template | sudo tee /etc/nginx/sites-available/app.conf >/dev/null

grep server_name /etc/nginx/sites-available/api.conf /etc/nginx/sites-available/app.conf   # твої домени

sudo ln -s /etc/nginx/sites-available/api.conf /etc/nginx/sites-enabled/api.conf
sudo ln -s /etc/nginx/sites-available/app.conf /etc/nginx/sites-enabled/app.conf

sudo nginx -t && sudo systemctl reload nginx
```

Нові сайти відрізняються від лабораторної значенням `server_name`, тож Nginx сам розподіляє запити
між ними за доменним ім'ям, а лабораторна працює як працювала. Перевір (поки без HTTPS):

```bash
curl -s -H "Host: $API_DOMAIN" http://127.0.0.1/version
```

---

## Крок 8. Сертифікати: `certbot --nginx`

**сервер**

```bash
sudo certbot --nginx -d "$API_DOMAIN" --redirect --agree-tos -m <твій email> --no-eff-email
sudo certbot --nginx -d "$APP_DOMAIN" --redirect --agree-tos -m <твій email> --no-eff-email
```

Окремий сертифікат на кожне ім'я: якщо з одним щось піде не так (наприклад, DNS), другий не
постраждає. Можна й один на обидва імені (`-d "$API_DOMAIN" -d "$APP_DOMAIN"`), тоді вони
оновлюються разом.

### Чим це відрізняється від `standalone`

| | `--standalone` (лабораторна) | `--nginx` (нові сайти) |
| --- | --- | --- |
| Хто відповідає на перевірку Let's Encrypt | сам certbot, власний мінісервер на порту 80 | уже працюючий Nginx |
| Чи треба зупиняти Nginx | так (порт 80 має бути вільний), звідси хуки | ні, сайти не вимикаються |
| Що робить з конфігом | нічого, лише кладе файли сертифіката | сам додає в блок `server` порт 443, шляхи до сертифіката й редирект з HTTP |
| Як шукає сайт | не шукає | за `server_name` у конфігах Nginx |

Тому для `--nginx` у файлах шаблонів лише HTTP-частина, а HTTPS-частину certbot дописує в **встановлену**
копію (`/etc/nginx/sites-available/api.conf`). Переглянь її: з'явилися рядки `listen 443 ssl`,
`ssl_certificate` і помітки `# managed by Certbot`. Ще одна причина, чому поверх цих файлів
не можна знову виконувати `envsubst`: це зітре HTTPS. Якщо шаблон довелося змінити, виконай
`envsubst` знову, а потім повтори команду `certbot --nginx -d ...` (існуючий сертифікат
використається повторно).

Після виконання certbot сам перезавантажує Nginx. Перевір:

```bash
sudo nginx -t
curl -s https://$API_DOMAIN/version
curl -sI https://$APP_DOMAIN | head -1
curl -sI http://$API_DOMAIN | head -3        # 301 на https
```

Якщо на сервері увімкнено файрвол, порти 80 і 443 мають бути відкриті (для лабораторної вони вже
відкриті, тож найімовірніше нічого робити не треба).

---

## Крок 9. Сайт (frontend): збираємо на своєму комп'ютері

На сервері сайт **не збирають**: `npm` на 1 ГБ пам'яті зайвий ризик. Збираємо локально з адресою
API, яка вшивається в код під час збірки (`VITE_API_URL`).

**PowerShell**

```powershell
cd frontend
$env:VITE_API_URL = "https://api.$domain"
npm ci
npm run build                                   # результат у frontend/dist
scp -r .\dist ${user}@${server}:/tmp/           # кладе папку /tmp/dist на сервері
```

**сервер**

```bash
sudo cp -r /tmp/dist/. /var/www/airport-app/
sudo chmod -R a+rX /var/www/airport-app
rm -r /tmp/dist
ls /var/www/airport-app            # index.html і assets/
```

Назви файлів у `assets/` містять хеш вмісту, тому після оновлення сайту старі файли можна
прибрати (`sudo rm -r /var/www/airport-app/assets` до копіювання нової збірки), а браузери одразу
підхоплять нові.

---

## Крок 10. Перевірка

**PowerShell**

```powershell
curl.exe -s "https://api.$domain/version"        # git_commit не "unknown"
curl.exe -s "https://api.$domain/health/ready"   # {"status":"ok","database":"ok","redis":"ok"}
curl.exe -s -i "https://api.$domain/countries"   # 401: без ключа не пускає
# CORS: сайт має право викликати API
curl.exe -s -i -H "Origin: https://app.$domain" "https://api.$domain/version" | Select-String "access-control"
```

У браузері відкрий `https://app.<домен>`, встав ключ із кроку 6, знайди рейс, забронюй місце, пройди
оплату тестовою карткою `4242 4242 4242 4242` (Stripe повертає на сторінку `/payment/success` вашого
сайту) і спробуй чат-асистента (WebSocket іде через `wss://api.<домен>/ws/assistant`).

---

## Крок 11. Підсумкова перевірка оновлення сертифікатів

Тепер у certbot три сертифікати: лабораторної (з власними хуками) та два нові. Перевір, що **всі**
оновлюються без помилок:

**сервер**

```bash
sudo certbot certificates          # три сертифікати, дати закінчення
systemctl list-timers | grep -i certbot     # автоматичне оновлення за таймером
sudo certbot renew --dry-run
```

У кінці має бути `all simulated renewals succeeded`. Під час репетиції Nginx на кілька секунд
зупиниться лише на оновленні лабораторного сертифіката (його хуки), а нові сертифікати
проходять перевірку через запущений Nginx. Якщо щось не вийшло, див. «Якщо щось пішло не так».

---

## Оновлення пізніше

**сервер**

```bash
cd ~/airport
git pull --ff-only
./deploy/deploy.sh
```

Якщо змінювався сайт, повтори крок 9 на своєму комп'ютері. Міграції бази запускаються самі при
старті контейнера `api`.

## Резервна копія бази

**сервер**

```bash
cd ~/airport
docker compose -f deploy/docker-compose.prod.yml --env-file backend/.env exec -T postgres \
  sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' > ~/airport-backup-$(date +%F).sql
```

Файл `.sql` містить дані, не клади його в git.

## Якщо щось пішло не так

| Симптом | Що перевірити |
| --- | --- |
| `deploy.sh`: API не став готовий | `docker compose -f deploy/docker-compose.prod.yml --env-file backend/.env logs --tail 50 api` (часто невірний `.env`: пароль, Stripe-ключ не `sk_test_`) |
| Контейнер зник без помилки | `dmesg \| grep -i -E "oom\|killed"`, `free -h`, `swapon --show` (чи ввімкнений swap) |
| `502 Bad Gateway` на `api.` | API не запущений: `docker ps`, `curl -s http://127.0.0.1:8000/health` |
| certbot: `DNS problem` / `NXDOMAIN` | немає A-запису для імені (крок 0) або він ще не поширився |
| certbot: `Could not find a server block` | у `sites-enabled` немає сайту з таким `server_name`; перевір крок 7 |
| Сайт відкривається, але порожній | у `/var/www/airport-app` немає `index.html` (крок 9) |
| У браузері помилка CORS | `CORS_ORIGINS` у `backend/.env` не збігається з адресою сайту; після зміни `./deploy/deploy.sh` |
| Після `renew` Nginx не працює | хуки кроку 4: `sudo systemctl start nginx` і перевір `pre_hook`/`post_hook` |

## Де що лежить

| Що | Де |
| --- | --- |
| Код | `~/airport` |
| Секрети | `~/airport/backend/.env` (лише на сервері, `chmod 600`) |
| Конфіги Nginx нових сайтів | `/etc/nginx/sites-available/api.conf`, `app.conf` (шаблони: `deploy/nginx/`) |
| Файли сайту | `/var/www/airport-app` |
| Дані PostgreSQL | том Docker `airport-prod_postgres_data` |
| Копія `/etc/nginx` | `/etc/nginx.bak-<дата>` |
| Копія `/etc/letsencrypt` | `/root/letsencrypt-backup-<дата>.tar.gz` |
