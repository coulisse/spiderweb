<img  align="center"  src="static/images/icons/icon-72x72.png"/> SPIDERWEB
===

### Ham radio cluster web viewer for DxSpider
[![GPLv3 license](https://img.shields.io/badge/License-GPLv3-blue.svg)](http://perso.crans.org/besson/LICENSE.html)
[![made-with-python](https://img.shields.io/badge/B.e.-Python-1f425f.svg)](https://www.python.org/)
[![made-with-javascript](https://img.shields.io/badge/F.e.-JavaScript-yellow)](https://www.javascript.com)
[![bootstrap](https://img.shields.io/badge/CSS%20Fwk-Bootstrap-purple)](https://getbootstrap.com/)
[![CodeFactor](https://www.codefactor.io/repository/github/coulisse/spiderweb/badge/development)](https://www.codefactor.io/repository/github/coulisse/spiderweb/overview/development)


- **Release:** v3.1.1
- **Author:** Corrado Gerbaldo - [IU1BOW](https://www.qrz.com/db/IU1BOW)
- **Mail:** <corrado.gerbaldo@gmail.com>
- **Licensing:** Gpl V3.0 see [LICENSE](LICENSE) file.
- **Languages:** This application is written in Python 3.15/flask,Javascript and HTML

___
**DXSpider** is a great DX Cluster software that has useful telnet interface. 
I wrote this application in order to add a web user interface to DXSpider and show the spots collected.
The user could see 50 spots at time and filter them by band, spotter continent and spotted continent.

**NOTE:**   starting from version 3.0, part of the changes to this application have been made with the help of AI (Claude, by Anthropic). The code is reviewed and tested by the author.

**NOTE:**   starting from the version 2.5.8 it will works only from Dxspider version V1.57 build 560 or greater.

For this application, I've used:
- **Bootstrap** for stylesheet CSS
- **Apache ECharts** for managing charts
- **qrz.com** For each callsing, found you can click on lens and you'll see him on qrz.com
- **flag-icon-css** [https://github.com/lipis/flag-icon-css](https://github.com/lipis/flag-icon-css) I used it to show the country flags 
- **ng3k.com** [ng3k.com](http://ng3k.com/misc/adxo.html) I used to get information about "Announced Dx Operations". Thanks to Bill/NG3K !!!
- **silso** [sidc.be/silso](https://sidc.be/silso/) used to show propagation trend in "Chart & stats" section
- **hamqsl** [www.hamqsl.com/solar.html](https://www.hamqsl.com/solar.html/) used to show solar and band conditions
- **kc2g** [prop.kc2g.com](https://prop.kc2g.com/) used to show MUF map


You can find my web site at [https://www.iu1bow.it](https://www.i1bow.it)

### Changelog
see file ["CHANGELOG.md"](docs/CHANGELOG.md)

### Install            

**1) DXSpider**
First of all you have to installed [DXspider](http://www.dxcluster.org/) and connected with some other cluster nodes.

**2) MariaDB / MySQL**
Then you have to install MariaDB on your web server, on the same server where DXSpider is running and configure DXSpider to use it: in your spider folder edit `local/DXVars.pm` adding these lines:
```DXWars.pm
# the SQL database DBI dsn
$dsn = "dbi:mysql:dxcluster:localhost:3306";
$dbuser = "your-user";
$dbpass = "your-password"; 
```
If you would change some MariaDB parameters, then you can find them in  `/etc/mysql/my.cnf` or `/etc/my.cnf`, depending on your distro.
If the database will not be created automatically, please see ["DB_ISSUES.md"](docs/DB_ISSUES.md) 

Is it possible that have also to install mariadb libraries. For Ubuntu:

```console
 foo@bar:~$ sudo apt-get install -y libmariadb-dev             
```


**3) Python modules**  
Python 3.12 or newer is required. `mariadb` and `bjoern` are compiled during the install, so you need a compiler and their libraries. For Ubuntu:
```console
foo@bar:~$ sudo apt-get install -y build-essential python3-dev libmariadb-dev libev-dev
```
The dependencies are managed with [uv](https://docs.astral.sh/uv/): they are declared in `pyproject.toml` and their exact versions are locked in `uv.lock`.

> **Note:** Starting from version 3.0, Spiderweb is installed only with uv. `pip` and `requirements.txt` are no longer supported.

Install uv ([instructions](https://docs.astral.sh/uv/getting-started/installation/)), then, in the main spiderweb folder:
```console
foo@bar:~$ cd spiderweb
foo@bar:~$ uv sync --locked --no-dev
```
uv creates the virtual environment in `.venv`. If the required Python version is missing, uv downloads it.

*Optional: Utility for band and mode management (dx2sp\_bands-modes.py)*

If you would reconfigure your band.json and mode.json basing on your DXSpider frequencie, you can use this utility, otherwhise you can use the standard "factory" frequencies.

A Python utility (`dx2sp_bands-modes.py`) in scripts folders is available to convert amateur radio band and mode data from a Dxspider configuration file to the JSON format used by Spiderweb (`bands.json` and `modes.json`).

**Warning:** Using this utility will overwrite the existing `bands.json` and `modes.json` files. Before proceeding, a backup copy of the original files will be created.

To run the utility:

1.  Open a terminal in the main Spiderweb directory.
2.  Execute the command:
    ```console
    foo@bar:~$ scripts/dx2sp_bands-modes.py
    ```
3.  Follow the on-screen instructions, entering the full path to your Dxspider `bands.pl` file (for example, `/home/sysop/spider/data/bands.pl`).

The utility will perform the following operations:

  * Reads the Dxspider `bands.pl` file.
  * Extracts band and mode information.
  * Converts it to the JSON format used by Spiderweb.
  * Saves the converted data to the `local/cfg/bands.json` and `local/cfg/modes.json` files, creating a backup of the existing files first.
  * Generates a report on the conversion process, indicating any unconverted bands or modes.
  * Offers the option to save the report to a file.

**Note:** You may need to adapt the default band and mode mappings within the Python script (`SPIDERWEB_BAND_MAP` and `SPIDERWEB_MODE_MAP`) if your Dxspider configuration uses different names or definitions.

#### Upgrade

Your configuration, users and data are in the `local` folder, which is not part of the repository: you can update the code with `git pull`, they are not touched.
```console
foo@bar:~/spiderweb$ git pull
foo@bar:~/spiderweb$ uv sync --locked --no-dev
```
then restart the application (for example `sudo systemctl restart spiderweb`). With Docker, pull the new image and recreate the container.

### Configuration  

All your settings are in `local/cfg/config.json`. The `local` folder is created at the first start of the application: until you save your configuration, the values of `local/cfg/config.json.template` are used.

Spiderweb is configured from the web, with the **administration page**. With Docker the main settings (database, telnet, administrator password) can also be given as environment variables: see [docs/docker.md](docs/docker.md).

#### Administration page

1. Start the application (see [Run test](#run-test) or [Production](#production)).
2. Open `/login` on your site (for example `http://localhost:5000/login`), or use the *Login* link in the menu bar.
3. Log in as `admin` with the initial password `password`. You have to change it before using the administration: do it **immediately**, since anybody can know the initial one. Then log in again.
4. Open `/admin`.

From the administration page you can:
- **edit the configuration**, with the **form** (tab *Form*, the default) or with the JSON (tab *Advanced (JSON)*), and press *Update*. Both save `local/cfg/config.json` after the same checks, and the wrong fields are marked in red. The form has the fields of every parameter (site, access and sessions, database, telnet, Google, menu with add, remove and reorder) and works also with a **poor `config.json`** of the previous versions: the keys that are missing are shown with their default value (marked *default*) and are not added to the file unless you change them; the keys that the form does not know are kept as they are. Passwords are hidden: leave them as they are to keep them. The JSON tab is for who prefers the text or has extra keys;
- **manage the users**: add, delete, change password or profile. Only the *Administrator* profile can use the administration page; the *Standard User* has no additional functions at the moment. Usernames have 4-20 characters: letters, numbers, dot, dash and underscore. Users created by an administrator, or whose password is reset by an administrator, must choose a new password at the first login.

After the login, the menu bar shows the icon of the person with your username (the link to your profile), the gear icon (administrators only, the administration page) and *Logout*.

**Password rules** (NIST SP 800-63B): at least 15 characters (up to 128), any character allowed. A passphrase of some words is the best choice. Composition rules (uppercase, digits, symbols) are not required, since they lead to predictable passwords; instead the common passwords (like `password` or `qwerty`) and the ones containing the username are refused. Wherever a password is set (change password, new user, password of a user), the page lists the rules and shows while you type which ones are satisfied and whether the password is acceptable; the server checks it again anyway.

> **Important**
> - Spiderweb works both with **http** and with **https**. With plain http the password of the login travels unencrypted: if the site is reachable from the Internet, or from a network you don't trust, put it behind HTTPS (for example with a reverse proxy or Cloudflare). Over https the session cookie is also marked *Secure*; behind a proxy that terminates https the cookie is marked only if you declare the proxy (see `proxy_hops` below).
> - After 5 failed logins in 15 minutes the address is blocked for the following 15 minutes, even with the right password. Behind a reverse proxy all the visitors have the address of the proxy, so they would share the count of the failures: set `proxy_hops` (see below) so that the application uses the real address of the visitor.
> - You cannot delete your own user or change your own profile. If at startup there is no administrator at all, `admin` is created with the initial password.
> - Sessions are closed when the application restarts.

**Forgotten password**: another administrator can set a new one. If there is none, stop the application and run, from the folder of the application, `uv run python -m lib.user_manager --reset-admin` (with Docker: `docker exec <container> python -m lib.user_manager --reset-admin`): it deletes the administrators. At the next start `admin` is created with the initial password.

**Where the users are.** In the SQLite database `local/data/users.db` (readable only by its owner). The users of the older versions, in `local/data/users.txt`, are imported at the first start and that file is renamed `users.txt.migrated`.

#### User registration

Off by default. Set `registration_mode` in the configuration (it needs no restart): a *Register* link appears in the menu bar.

| `spot_send_enabled` | `true` lets the logged in users send spots to the cluster (default `false`, see [Sending spots from the web](#sending-spots-from-the-web)) |
| `spot_send_as_user` | `true`: the spot is sent with a login of the user on the cluster, so the spotter is the user (default `false`: the login of the site) |
| `google_login` | `{"enabled": false, "client_id": "", "client_secret": ""}`: login with Google, see [Login with Google](docs/google-login.md). The secret is hidden in the administration page |
| `registration_mode` | what happens |
|---|---|
| `off` | no registration (default) |
| `approval` | the account is created *pending* and works only after an administrator approves it |
| `open` | the account works at once |

1. The visitor enters at `/register` the **callsign** (compulsory: it is the username, without `/P` or other suffixes; the prefix must be known), the password, and an optional email address. The password follows the [rules](#administration-page) and is chosen by the user: nothing has to be sent by email. An address can send 3 requests per hour, and 100 requests at most can wait.
2. With `approval`, the requests are listed in the administration page, in *Registration requests*. Check the callsign (for example on QRZ.com), then press *Approve* or *Reject*. Until then the user who logs in is told that the registration is waiting. A request that nobody answers is deleted after 7 days. If somebody registers the callsign of another person, reject the request: the callsign becomes free again.
3. *Approve* activates the account (profile *Standard User*); *Reject* deletes it. In both cases the email address of the request is deleted.

The account is only for this web site. If your DXSpider requires registered users, you still have to register the callsign there (`set/register CALL` and `set/password CALL password`).

#### Sending spots from the web

Off by default, because a spot is public on the cluster. Set `"spot_send_enabled": true` in the configuration (it needs no restart): the users who are logged in see *Send spot* in the menu.

- The user enters the callsign, the frequency in kHz and a short comment. The frequency must be in one of the bands of `bands.json`. Only users whose username is their callsign can send spots (the comment is sent as it is written, with at most 30 characters).
- The spot is sent with the telnet login of the node (`telnet_user` of the configuration), as `dx FREQ CALL comment`. That login must be allowed to send spots on your DXSpider (it is the callsign the web site uses to connect), so on the cluster the spot appears as sent by the node, and nothing in the comment says who sent it.
- With `"spot_send_as_user": true` the site logs in to the cluster with the callsign of the user instead, so the spotter is the user. The callsigns of the users are not verified by the cluster: use it with `registration_mode` set to `approval`. If the user is already connected to the cluster with that callsign, the cluster refuses the second connection and the user is told. The cluster lets the users choose: whoever has set a password there (`set/password`, from a telnet connection) types it in the *Send spot* page, in a field that is optional. After the first spot accepted it is saved encrypted (key next to the users database) and used for the next ones; a password that the cluster refuses is deleted, and the user can ask to forget it. If the cluster asks for a password and none is given, the spot is refused and the user is told. Without a password on the cluster, anybody could spot with the callsign of another user: the registration of the site should be approved by an administrator.
- Nothing is sent to the cluster except that line: callsign, frequency and comment are checked and no control character is accepted.
- Limits: 10 spots every 10 minutes for each user, 60 every hour for the whole site, and the same station on the same frequency is not accepted twice in 5 minutes.
- The answer of the cluster is shown to the user. If it looks like a refusal (*sorry*, *not allowed*, ...) the user is told that the spot was not accepted.

#### Login with Google

Optional, off by default: users can register and log in with their Google account (the callsign is always asked). It works only with https (or `localhost`) and needs an application created on Google (client id and secret): follow the guide [Login with Google](docs/google-login.md), then add the `google_login` block to the configuration.

#### Two-step verification
Every user can turn it on in the *Profile* page (it works with or without Google, also with plain http). The user scans a **QR code** with an authenticator app on the phone (Google Authenticator, Microsoft Authenticator, Aegis, FreeOTP, 2FAS...) and confirms with the first code; the site then shows 8 **recovery codes**, once. From then on, after the password (or after Google) the login asks the 6-digit code of the app, or a recovery code. The QR code is drawn by the site: the secret is never sent to a third party.
- **Limits.** The wrong codes count like the wrong passwords (the address is blocked after 5), and each user is limited to 10 wrong codes in 15 minutes from any address. A code can be used only once.
- **Turning it off.** The user needs a code (or a recovery code) and the password. If a user loses the phone and the recovery codes, an administrator turns it off in the users table of the administration page (*2-step* column).
- **What is stored.** In `local/data/users.db` (readable only by its owner) the secret of the app and the hashes of the recovery codes. Keep the file and its backups private.

#### Sessions and secret keys
- **Lifetime.** A session lasts `session_hours` hours from the login (default 12, from 1 to 720); then the login is asked again.
- **Password.** When a password is changed or reset, the sessions opened with the old one stop working at once.
- **Keys.** The keys that sign the sessions are created the first time the application starts and saved in `local/data/secret_keys.json` (readable only by its owner), so the logins survive a restart. Every 30 days a new key is created; the previous one is kept only as long as a session signed with it can still be alive, so nobody is logged out by the rotation. Do not share or commit the file: anybody who knows a key can forge a session.
- **Your own key.** To use a fixed key, for example with several instances, set the `SPIDERWEB_SECRET_KEY` environment variable to a random text of at least 32 characters. It is then neither saved nor rotated.

### Run test
Now, you can run your web application with the following command:
```console
foo@bar:~$ uv run --no-dev webapp.py
```
The flask default port is 5000, so you can see your web app, typing `http://localhost:5000` in your web browser.
Keep in mind that the flask web server, usually is used as a test server.

### Production
There are some ways to use it in production. 

My configuration is:
Cloudflare + Nginx + Bjoern

**Bjoern is a lightweight WSGI for python.**

It is already among the dependencies installed by `uv sync` (it needs `libev-dev`).

If you want you can make it as a _daemon service_.
Create and edit a file named for example spiderweb.service (in the systemd folder)

```console
foo@bar:~$ sudo nano /etc/systemd/system/spiderweb.service
```
Below an example of configuration, keep in mind that it is just an example (you have to put your data for your application [here a little guide](https://linuxhandbook.com/create-systemd-services/)   ):
```console
[Unit]
Description=bjoern instance spiderweb
After=network.target
After=multi-user.target

[Service]
User=web
Group=www-data
Type=simple
WorkingDirectory=/home/web/spiderweb
Environment="PATH=/home/web/spiderweb/.venv/bin"
ExecStart=/home/web/spiderweb/.venv/bin/python3 /home/web/spiderweb/wsgi.py

[Install]
WantedBy=multi-user.target
```

Then you can install and start the daemon:
```console
foo@bar:~$ sudo systemctl enable spiderweb.service
foo@bar:~$ sudo systemctl start spiderweb.service
foo@bar:~$ sudo systemctl status spiderweb.service

● spiderweb.service - bjoern instance spiderweb
   Loaded: loaded (/etc/systemd/system/spiderweb.service; enabled; vendor preset: enabled)
   Active: active (running) since Sun 2020-10-25 09:56:35 UTC; 8h ago
 Main PID: 6518 (python3)
    Tasks: 1 (limit: 420)
   CGroup: /system.slice/spiderweb.service
           └─6518 /home/web/spiderweb/.venv/bin/python3 /home/web/spiderweb/wsgi.py

Oct 25 09:56:35 dxcluster01 systemd[1]: Started bjoern instance spiderweb.
```
Now you can install and configure **NGINX**

Install with:  
```console
foo@bar:~$ sudo apt install nginx
```

Configure:
```console
sudo nano /etc/nginx/sites-available/myapp
```

```console
server {
    listen 80;
    server_name iu1bow.it www.iu1bow.it;
    location ^~ /.well-known/ {
      alias /home/web/verify/.well-known/;
    }

    location / {
        ssi off;
        include proxy_params;
        proxy_pass http://localhost:8080/;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}

```

For SSL, I'm using [Cloudflare](https://www.cloudflare.com/). This is a free service that allow you to use https and a proxy cache. 


**Search engine indexing:** when you are on-line, if you would to index your website on search engines, you have to generate a file named sitemap.xml and put it in /static/ folder. There are many tools to generate sitemap.xml, for example [www.xml-sitemaps.com](https://www.xml-sitemaps.com/)

**Index on MySQL:** if you would to increase speed on callsign search, you could define some index on the table 'spot'. You can see more details on ["create_mysql_index.sql"](scripts/create_mysql_index.sql)

### Docker

<img src="https://cdn.jsdelivr.net/gh/devicons/devicon/icons/docker/docker-original.svg" alt="Docker logo" width="96">

Read the [Docker usage guide](docs/docker.md).

### Filters

The toolbar above the spots has the **DX Call(s)** box and one button for each **Band** and **Mode**: touch a button to show only that band or mode, touch more of them to add, and touch the last one again to go back to all. The filters in use are listed below as small buttons: touch one to remove it, or *Clear all*. There is no *Search* button: the list changes as soon as a filter changes.
**More filters** opens the other filters: a side panel on large screens, a sheet from the bottom on phones.

- **DX Call(s)** accepts wildcards: `*` stands for any characters and `?` for one character, for example `OE5*` or `K1?`. The same works in the *callsign* search box of the menu bar.
- **Comment** filters on the text of the comment: *contains* `CQ JA` shows the spots with both words, `PSK|CW` the spots with one of the two; *does not contain* `POTA QRP` hides the spots with one of the words. It is not related to the Mode filter.
- **Only announced DX operations** shows only the spots of the stations announced on [NG3K](https://www.ng3k.com/misc/adxo.html).
- The click on the mode of a spot (FT8, CW...) sets the **Mode** filter. *CW* and *PHONE* do not include the digital segments of the bands.
- The settings of the filters are kept in a cookie; *Clear all* and the *Reset* button of the panel delete it.

### Mobile
This application is designed for desktop and mobile phone. It is a [PWA](https://en.wikipedia.org/wiki/Progressive_web_app), so it could be installed and used like an app on mobile.

### API

All the JSON routes used by the pages (spots with filters, country of a callsign, data of the charts) are documented with **OpenAPI**: the page `/api.html` of your site shows them with examples, and `/openapi.json` is the document, to be loaded in Swagger Editor, Postman or a code generator. The bands, modes and continents of your configuration are in it. The page is in the default menu of new installations; to add it to an existing one, add `{"label":"API", "link": "/api.html", "external": false}` to `menu.menu_list`.

**Country of a callsign**

You can retrive some information about a callsign with **callsign**; for example:  [www.iu1bow.it/callsign?c=IU1BOW](https://www.iu1bow.it/callsign?c=IU1BOW)

**Is the site alive?**

`GET /ping` answers `{"status": "ok"}` as long as the site runs. It does not use the database and it is never cached, so a monitor (or the `HEALTHCHECK` of a container) can ask it every minute.


### Development
**Directory structure**
```
/                 . main application files
├── cfg           . standard configuration files 
├── docs          . documentation
├── lib           . python libs used for the application
├── local         . local created at the first startup
│   ├── cfg       . created copying cfg files form /cfg folder. put here your config.json with your setting
│   ├── data      . created at the first startup. Your data like visits.json will put here
│   └── log       . application log
├── scripts       . utility scripts for testing, build etc.
├── static        . static files css, js, data, html, images etc.
│   ├── css       .
│   │   ├── dev   . development css not minifyed/uglifyed
│   │   └── rel   . release css minifyed/uglifyed  (do not change these files)
│   ├── data      . application data (world.json)
│   ├── images    . static images
│   │   └── icons . static icons
│   ├─── js       .
│   |   ├── dev   . development js not minifyed/uglifyed
│   |   └── rel   . release js minifyed/uglifyed  (do not change these files)
|   └─── pwa      . power web application in order to run offline      
└── templates     . html templates used by python flask for serve the web pages
```
**Application description**

The **server** entry point ```webapp.py``` is in the root folder: it configures the logging and creates the application with `create_app()` (package ```lib/web```). The routes are split by subject: `auth_routes.py` (login, password, registration request), `admin_routes.py`, `pages_routes.py` (html pages) and `api_routes.py` (JSON used by the pages); `security.py` sets the security headers and `context.py` holds the services shared by the routes. It is wrapped by ```wsgi.py``` for using with **bjoern** server.

`create_app()` accepts the services (configuration, data, users...) as arguments, so the routes can be tested without database and network: see `tests/test_routes.py`.

Static files (css, js...) are in ```static``` directory: here there are subdirectories: 
- ```dev```  where you can edit and modify sources
- ```rel```  here there are release files created with the building process and used in production

**Lint**

For lint javascript I use **ESLint**. You can install with ```npm init @eslint/config```
For lint python you can use **pylint**: ```uv run --with pylint pylint lib webapp.py```

**Dependencies and tests**

```console
foo@bar:~$ uv sync                 # also installs the development tools
foo@bar:~$ uv run pytest           # run the tests
foo@bar:~$ uv add <package>        # add a dependency
foo@bar:~$ uv lock --upgrade       # upgrade the locked versions
```
After changing the dependencies, commit both `pyproject.toml` and `uv.lock`.

**Building process**

Prerequisites:
| **Component** | **Description**                                    | **Install command**             |
|---------------|----------------------------------------------------|---------------------------------|
| npm           | a packet manager for javascript                    |  depend on your os. See [official page](https://docs.npmjs.com/downloading-and-installing-node-js-and-npm) |
| uglify-js     | npm component used to minify and uglify javascript | ```npm install uglify-js -g```  |
| css-minify    | npm component used to minify css                   | ```npm install css-minify -g``` |


You can build the software for test (dev), or for production (release) environments.
Launch:
- ```scripts/build.sh -d``` for dev environment

- ```scripts/build.sh -r``` for release environment


### Screenshots
----------

**desktop**

<img src="docs/images/01_desktop_main.png" width="400"/>
<img src="docs/images/02_desktop_plot.png" width="400"/>


**mobile**

<p float="left">
<img src="docs/images/m01_mobile.png" width="200"/>
<img src="docs/images/m02_mobile.png" width="200"/>
<img src="docs/images/m03_mobile.png" width="200"/>
<img src="docs/images/m04_mobile.png" width="200"/>
</p>

