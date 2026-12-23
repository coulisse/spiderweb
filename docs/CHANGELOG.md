### Change log
Date: 23/12/2026
Release: v3.1.1

**CHANGES**
- code scanning alerts: the log messages about `SPIDERWEB_ADMINPASSWORD` are fixed texts (the reason why a password is refused is no longer written), and the redirect after the login is checked in the form recognised by CodeQL

---

Date: 23/12/2026
Release: v3.1.0

Docker configuration through environment variables, a connection indicator and some fixes. It includes the changes prepared as v3.0.1, which was not released.

**CHANGES**
- the menu bar shows the state of the connection to the database (*Live Feed: CONNECTED / DISCONNECTED*), checked every 30 seconds with the new `GET /status` (cached for 10 seconds, documented in the API) (suggestion in issue #109)
- Docker: the main settings can be given as environment variables (`SPIDERWEB_DB_*`, `SPIDERWEB_TELNET_*`, `SPIDERWEB_INTERVAL`, `SPIDERWEB_CLUSTER_CALLSIGN`, `SPIDERWEB_CLUSTER_EMAIL`, `SPIDERWEB_ADMINPASSWORD`): they override `config.json` and are saved in it, their fields are read-only in the administration page, and the password of `admin` set by the environment cannot be changed from the web (issue #108). See [docs/docker.md](docker.md); when the JSON editor changes a value that an environment variable sets, the page says that it was not changed
- security: the check of the page to go to after the login is written in the form recognised by CodeQL (alert `py/url-redirection`); the behavior is the same
- charts: when the database cannot be reached (wrong parameters, or not started yet) the data are asked again after one minute instead of after the whole period (up to 24 hours); the providers replaced by a configuration reload stop their timers (issue #109)
- Docker documentation: Compose example with a healthcheck (issue #110)

---

Date: 13/12/2026                    
Release: v3.0

This is a major release: the installation, the configuration and the login changed. The version 2.6 was never published, its changes are in this one.

**HOW TO UPGRADE FROM 2.5.8**
- the dependencies are managed only with [uv](https://docs.astral.sh/uv/) (Python 3.12 or newer): `requirements.txt` has been removed and `pip` is no longer supported. Install uv, then run `uv sync --locked --no-dev` in the main folder; a virtual environment made by Anaconda or `pip` is not used any more
- the application runs from the new virtual environment (`.venv/bin/python wsgi.py`): update the service (systemd, supervisor, nohup scripts) accordingly
- existing installations keep their own `local/cfg` files: to get the country fixes, copy `cfg/country.json` over `local/cfg/country.json`
- the users move from `users.txt` to the SQLite database `local/data/users.db`: it is imported at the first start. The initial administrator password has to be changed before using the administration page
- everybody has to log in again once after the update (the secret keys of the sessions are new and the logins expire after `session_hours`)
- behind a reverse proxy (nginx, Cloudflare...) set `proxy_hops` (usually `1`): without it the application thinks the site is on plain http, so the button *Continue with Google* is not shown and the addresses of the visitors are the ones of the proxy. In nginx send the `Host` header once (`include proxy_params;` already sets it: do not repeat `proxy_set_header Host $host;`, or the host is written twice)
- to use the login with Google see [docs/google-login.md](google-login.md): it is off by default; write the *Return address* (`https://your.site/auth/google/callback`) in the configuration and the same address in the Google console
- saving the configuration no longer waits for the data to be updated: the page answers at once and a banner tells when the data are ready (it can take a few minutes with a large database); in the meantime the site keeps showing the previous data

**CHANGES**
- security: spot queries use bound parameters, preventing SQL injection
- security: the queries of the charts too use bound parameters; the values of `bands.json` and `continents.json` are never written in the SQL, and they must be numbers where numbers are expected
- the download of the country file (cty) has a time limit, and a failed download no longer replaces the good file
- a `websdr_url` that is not a text is reported in the administration page instead of causing an error
- security: after login, redirect only to pages of the site
- the configuration can be edited with a form in the administration page (all the parameters, the menu with add, remove and reorder); it works with poor `config.json` files without adding keys, keeps the unknown keys and hides the passwords; the JSON editor is still there (tab *Advanced*)
- accessibility and SEO (Lighthouse, from 89-94 to 100 on almost every page): a `<main>` landmark in every page, names for the selects, `aria-invalid` only on the wrong fields, the rules of the password are always a list, the close link of the callsign list is a button, colors with a contrast of at least 4.5:1 (links, outlined buttons, `code`, badges, rules of the password)
- the button of the sound for the new spots is in the menu bar of every page (it was only in the spot list, so the menu changed from page to page)
- the menu bar shows who is logged in (the icon of the person and the username; the full name in the tooltip) and the administration link is a gear icon without words; the login message says the user
- the menu bar no longer splits its items on two lines (it collapses under 1200 px instead, and the clock appears from 1400 px)
- two-step verification with an authenticator app (TOTP): the users turn it on in their profile scanning a QR code, with recovery codes; the code is asked after the password or after Google (an administrator can turn it off for a user who has lost the phone)
- the scripts and the service worker are loaded with absolute addresses: pages in a folder (e.g. `/account/mfa/setup`) did not load them
- the pages that show a secret, and the login, registration and change password pages, are sent with `Cache-Control: no-store`
- the content security policy lets the login with Google redirect from the account page, and no longer has an empty `nonce` on the pages without scripts
- the spot list reserves the space of its 50 rows while loading, and the icons keep their box until their font is loaded: the page below no longer moves (Lighthouse *Cumulative Layout Shift*); the font of the icons is requested at once
- spot form: every wrong field is marked, and *Send spot* is in the menu after the other items; callsigns with a digit at the end (e.g. IU1BOW2) are accepted
- new look of the filters of the spot list, usable on phones too: bands and modes are buttons in a toolbar, the active filters are shown and can be removed with a touch, the other filters are in a panel (a sheet from the bottom on phones), and the list is updated at every change, without the *Search* button
- the logged in users can send spots to the cluster from the web page *Send spot* (off by default, `spot_send_enabled`): checked values, limits for each user and for the site; the comment is sent exactly as the user writes it, with at most 30 characters; with `spot_send_as_user` the spot goes out with the callsign of the user (a login on the cluster; the optional password of the user on the cluster is saved encrypted after the first spot accepted)
- `GET /ping`: answers `ok` when the site is alive, without the database and without cache (for the monitors)
- the menu entry *Account* is now the icon of a person with the caption *Profile*
- login and registration with a Google account (OpenID Connect with PKCE, optional and off by default, no domain written in the program): the callsign is asked after Google, the account follows `registration_mode`; link and unlink on the new account page. Authlib is a new dependency, loaded only when the feature is enabled
- the users are in a SQLite database (`local/data/users.db`) instead of `users.txt`, which is imported at the first start; the forgotten administrator password is recovered with `python -m lib.user_manager --reset-admin`
- the filters of the spot list are saved in a technical cookie. Issue: [#83](https://github.com/coulisse/spiderweb/issues/83)
- custom DXSpider prompts are accepted when reading the connected users. Issue: [#78](https://github.com/coulisse/spiderweb/issues/78)
- fixed flags of Cabo Verde, Dem. Rep. of the Congo and North Macedonia **MANY THANKS** [@DocViper666](https://github.com/DocViper666)
- Docker image: includes the default configuration files (not the personal ones); at startup the missing ones are copied to local/cfg
- fixed errors ignored while creating the local folders
- Docker image based on Python 3.15
- updated backend libraries (pandas 3, telnetlib3 5 and others) and frontend libraries (Bootstrap 5.3.9, ECharts 6, Tom Select 2.7, Flag Icons, Bootstrap Icons)
- updated GitHub Actions; fixed the version file path in the release workflow; pull requests no longer publish the Docker image
- added unit tests
- **the dependencies are managed only with uv** (`pyproject.toml` and `uv.lock`): `requirements.txt` has been removed, pip is no longer supported
- fixed `webapp.py` failing when run directly
- fixed dx2sp_bands-modes.py: it now writes in local/cfg, read by the application
- **removed the config.sh utility**: the configuration is done from the administration page
- security: the initial password must be changed before using the administration
- security: the default admin user is created only if there is no administrator
- administrators cannot change their own profile
- the pages where a password is set (change password, new user, password of a user) show the rules and, while the password is typed, which ones it satisfies and whether it is acceptable; the same check is done by the server
- new password policy following NIST SP 800-63B: at least 15 characters, no composition rules, common passwords refused; also applied when an administrator sets a password, which now has to be changed at the next login
- usernames: 4-20 characters, only letters, numbers, dot, dash and underscore (the ':' character corrupted the users file)
- removed the unused *Editor* profile
- issue #26: filter on the text of the comment, done by the server so it works on all the spots: words separated by space must all be there, `A|B` means one of the two, and a second box hides the spots with the given words. A client side text search was also in the fork wifi75/spiderweb (Tiziano Cassone, IU3CYV, commit c43f4a6)
- issue #35: self registration of the users with their callsign (compulsory, it is the username) and a password they choose, so no email is needed. `registration_mode`: `off` (default), `approval` (an administrator approves the account in the administration page) or `open`; requests not answered in 7 days are deleted. Proposed by HB9VQQ; a similar page was shown by videobuff/spiderweb (PA0ESH): this one is written from scratch
- the page titles show the callsign of the node set in the configuration instead of IU1BOW (idea from the fork DocViper666/spiderweb, OE5JFE)
- usernames and login accept 3 characters (a callsign can be that short)
- issue #82: the connection to the database and its pool are managed by SQLAlchemy (with the mariadb connector); the queries stay in plain SQL with bound parameters. The warning of pandas about the connection is gone
- issue #40: the Mode filters CW and PHONE no longer include the digital segments of the bands (FT8 spots were shown with CW selected on the bands where `cfg/modes.json` overlaps them)
- issue #48: wildcards `*` and `?` in the DX callsign filter and in the callsign search
- issue #61: new filter *Only announced DX operations*
- issue #91: headphones icon on every spot that opens a WebSDR tuned on the spot (configurable with `websdr_url`, and hidden with `websdr_enabled: false`; enabled by default). Idea from the fork wifi75/spiderweb (Tiziano Cassone, IU3CYV)
- issue #96: the visitor counter counts the first address of `X-Forwarded-For` (and of `CF-Connecting-IP`), so it works behind a proxy that sends a list of addresses
- issue #84: documented how to upgrade with `git pull`
- the secret keys of the sessions are saved in `local/data/secret_keys.json` (or taken from the `SPIDERWEB_SECRET_KEY` variable) and rotated every 30 days, keeping the old key while a session may still use it: the logins survive a restart and a rotation
- new `session_hours` setting (default 12): the logins expire; changing or resetting a password ends the sessions opened with the old one (everybody has to log in once after this update)
- JSON routes answer with the `application/json` type, and refuse a missing or wrong input with a 400 error instead of a 500
- the tests run in CI (GitHub Actions) on every push and pull request
- documented API: `/openapi.json` (OpenAPI 3.0) and the page `/api.html`, with the filters, the answers and `curl` examples; a test checks that the document and the routes stay in step
- new `proxy_hops` setting: behind reverse proxies the real address and protocol of the visitor are used (login limit, visitor counter, *Secure* cookie and HSTS over https); the `X-Forwarded-*` headers are ignored when it is 0
- the charts data are refreshed by one shared mechanism: an error of the database no longer stops the refresh for ever, and the previous data are kept
- `webapp.py` is split in the package `lib/web` (application factory `create_app()`, routes by subject, security headers); the routes are tested with Flask's test client
- the nonce of the inline scripts is now one for each request (it was shared by all the requests); removed the obsolete `X-XSS-Protection` header
- fixed: the error page shown when the configuration is not loaded did not exist (HTTP 500); `/offline.html` was not served; a spot request without the last row number failed; `/register` was listed in the sitemap even when disabled
- the configuration saved from the administration page is validated (types, ranges, safe menu links); the previous file is kept as `config.json.bak`, which is used if `config.json` gets broken; the passwords are not shown in the page (`********` keeps the stored value)
- removed the obsolete `enable_cq_filter` key from the configuration template
- the UTC time of the spots is now in a real table cell (it was a `div` directly inside the row). The problem was noticed in the fork wifi75/spiderweb (Tiziano Cassone, IU3CYV)
- the site can be used also with plain http: the session cookie is marked *Secure* only over https (before, the login did not work over http)
- the session cookie is no longer readable by JavaScript (HttpOnly)
- login: after 5 failed attempts from the same address in 15 minutes, that address is blocked for 15 minutes
- the HSTS header is sent only over https, with a duration of one year
- a country missing in `cfg/country.json` no longer empties the whole spot list: the spot gets the generic flag and a single warning is logged. Taken from the fork wifi75/spiderweb (Tiziano Cassone, IU3CYV)
- the mode of each spot (FT8, FT4, CW, SSB...) is shown near the frequency; a click on it sets the *Mode* filter of the side panel (new options FT8 and FT4), a second click on the same mode selects them all again. Idea from the fork wifi75/spiderweb (Tiziano Cassone, IU3CYV), written again using the band plan of `cfg/modes.json`
- optional beep for the new spots, with an on/off icon in the menu bar (off by default, kept in the `spiderweb_sound` cookie). Idea from the forks wifi75/spiderweb (Tiziano Cassone, IU3CYV) and 9M2PJU/spiderweb, written again
- Login, Admin and Logout links in the menu bar
- scripts can be run from any folder
- upgraded flag icon css
- upgraded tom select css and js
- added bandplan: remember you have to configure menu (starting from template). Issue: [#47](https://github.com/coulisse/spiderweb/issues/47)
- added utility for convert DXSpider bandplan to Spiderweb configuration
- version.txt moved from cfg to static folder
- modified path management. Non you don't have to modify cfg folder. When spiderweb start, it copy cfg to local/cfg and you can change config.json inside local/cfg
- also when it start, it create a local/data folder (if it not exist). In this folder you can find your data (like visits.json)
- added Dokerfile and .dockerignor in order to dockerize the application. You can dockerize it using scripts/docker_build.sh
- added a login ad administration page, for edit configurations and users
- upgrade flask to fixed security issue [#34](https://github.com/coulisse/spiderweb/security/dependabot/34)
- added dynamic sytemap.xml (for search engines indexing)
- code refactoring
- removed config for cq_filter (we will use always cq filter)
- managed a specific csp for echart plots 
___
Date: 25/04/2025                    
Release: v2.5.8

**NOTE** starting from this version works only from dxspider version 560+
- Fixed Security Issue [#92](https://github.com/coulisse/spiderweb/pull/92)
- Fixed Issue [#88](https://github.com/coulisse/spiderweb/issues/88)   **MANY THANKS** [@s50u](https://github.com/s50u)
___
Date: 29/12/2024                    
Release: v2.5.7.4
- Fixed Issue [#80](https://github.com/coulisse/spiderweb/issues/80)
- Fixed Issue [#79](https://github.com/coulisse/spiderweb/issues/79)
- Ficex Security issue [81](https://github.com/coulisse/spiderweb/pull/81)
___
Date: 27/12/2024               
Release: v2.5.7
- Improved telnet connection - Issue [#69](https://github.com/coulisse/spiderweb/issues/69)
___
Date: 08/12/2024 
Release: v2.5.6
- porting to python 3.13
- managed strange string with 2 commas from ng3k
- removed telnetlib and used telnetlib3
- issue [#68](https://github.com/coulisse/spiderweb/security/dependabot/27)
- issue [#62](https://github.com/coulisse/spiderweb/issues/62)
- Tom Select library updated
___
Date: 01/12/2024 
Release: v2.5.5
- merged modified of DocViper666 in order to manage different field name in config.json
- fixed somr security issues
- updated flag-icon css 
- fixed issue reading corrupted visit json
___
Date: 31/03/2024 
Release: v2.5.4
- tested with Python 3.12
- replaced mysql driver with mariadb driver
- upgraded Echarts lib from 5.3 to 5.5
- upgraded flag-icon-css lib from to 7.2
- upgraded bootstrap to 5.3.3
- issue [#51](https://github.com/coulisse/spiderweb/issues/51): added total number of users & nodes connected Issue
- issue [#56](https://github.com/coulisse/spiderweb/issues/56): added a simple counter
- issue [#58](https://github.com/coulisse/spiderweb/issues/58)
  
___
Date: 10/03/2024 
Release: v2.5.3
- adapted card size and text for mobile
- removed monitor
- removed cookie consent banner, since this application uses only technical cookies
- issue [#51](https://github.com/coulisse/spiderweb/issues/51)   -- just for caching
- security issue [#22](https://github.com/coulisse/spiderweb/security/dependabot/22)
  
___
Date: 03/12/2023 
Release: v2.5.2
- security issue #46.
- csp report
- Added esclusion for FT4 and FT8. Thanks to HB9VVQ
- Added filter on dx spot callsings. Thanks to HB9VVQ. Issue [#39](https://github.com/coulisse/spiderweb/issues/39).
- Sanitized callsign input
- Added propagation page with MUF Map. Issue [#27](https://github.com/coulisse/spiderweb/issues/27). Thanks to Paul Herman and Andrew Rodland 

___
Date: 12/11/2023 
Release: v2.4.5.1
- managed telnet password
- issue [#34](https://github.com/coulisse/spiderweb/issues/34)
- issue [#38](https://github.com/coulisse/spiderweb/issues/38)

___
Date: 11/11/2023 
Release: v2.4.5
- added "back to top" button
- enancement request #44  :  added reset filter
- fixed dependencie #32 : mysql connector
- fixed FT8 frequency on CW 6 meter band #40
- upgraded echarts library from 5.4.1 to 5.4.3
- upgraded flag icons library from 6.6.0 to 6.15
- upgraded bootstrap to 5.2.3

___
Date: 26/02/2023 
Release: v2.4.4
- replaced multipart form post with url encoded for security reasons
- fixed bands and continents in band activity chart
- upgraded Werkzeug to 2.2.3
- changed some api call from get to post method in order to not caching it
- fixed flags of Scothland and Northern Ireland

___
Date: 11/02/2023 
Release: v2.4.2
- changed cache-control header
- fixed Layout scrolling (SEO)
- first time spot load: not show cyan background
- efactor of the plot code
- fixed issue #31
- added PWA cache and improved service worker for offline

___
Date: 25/01/2023 
Release: v2.4.1.2
- fixed issue #30  bug on callsign search

___
Date: 23/01/2023 
Release: v2.4.1.1
- fixed issue #29  bug on callsign search

___
Date: 19/01/2023 
Release: v2.4.1
- changed dimensions of spots in world dx spost charts
- managed empty data in data providers for charts
- removed jQuery: migrated to vanilla javascript
- for spot refresh get only new spots starting from last rowid
- modified building script 
- moved cty file in data directory
- fixed issue #28
- cut comments too long
- charts layout changed
- reduced javascripts
- fixed issue #11 cookie consent request for non-https website

___
Date: 01/01/2023 
Release: v2.4
- migration to python 3.11
- added descriptions to continents
- fixed issue #23: Wrong flag for Cocos (Keeling) Islands
- proposal for improvements #25 (charts titles, removed link from connected nodes)
- reenginering of graph & stats
- upgraded bootstrap icons
- upgraded flag icons
- added new propagation chart https://sidc.be/silso/
- added Content Security Policy
___
Date: 28/09/2022 
Release: v2.3.4
- fixed issue #22 propagation_heatmaps.sh fails with 'Passing a Normalize instance simultaneously with vmin/vmax is not supported.' 
- replaced seaborn styles since are deprecated
___
Date: 23/08/2022                         
Release: v2.3.3
- modified minified system
- fixed qso_world_plot.py that hangs
___
Date: 23/08/2022                         
Release: v2.3.2
- upgraded Numpy library for security issues
- upgraded Mysql library for security issues
- upgraded to bootstrap 5.2
- upgraded flag-icon-css to 6.6.4
___
Date: 28/04/2022                         
Release: v2.3.1
- Fixed bug on adxo json that block entire website!
- upgraded Pillow library for security issues
___
Date: 04/03/2022                         
Release: v2.3
- lint on code with codefactor
- added new world qso in lasth month plot
___
Date: 13/01/2022                         
Release: v2.2
- fixed country code of Curacao
- managed CTY.dat file for a more precise localization of callsign
- bootstrap upgraded to 5.1.3
- added UTC clock in menu bar
- added cookie consent banner
- updated flag-icon-css
- modified modes.json in order to improve modes filter
- fixed forecast on  months plots
- upgraded pillow library to 9.0 for security issues
___
Date: 04/12/2021                         
Release: v2.1
- created a new "spider" icon
- jquery upgraded to 3.6
- bootstrap upgraded to 5.0.2
- managed connection error to telnet host 
- used a base template in order to put all csv/scripts on a page
- keywords changed
- added version to page footer
- created a build script in order to automating versioning and others
- added security policy in meta tag
- added cross-site request forgery security
- added security headers
- added cache control headers
___
16/05/2021: 2.0.2   
- Fixed frequency mode on 40 meters                                                    
- Fixed unicode query
- used qry.py also inside webapp.py
- replaced MySqlDb with mysql.connector
___
14/05/2021: 2.0.1   
- Addded installation with requirements                                                
___
06/05/2021: 2.0     
- Migrated to bootstrap 5                                                               
- Migrated to python 3
- Added configuration in config.json for telnet and mail address (so you can avoid to change index.html file)
- In the spot list, moved the country columns, after flag
- When press "search", collapse filters form
- Added mode filter
- fixed label on qso/months plot
- removed link to country-flags.io and used https://github.com/lipis/flag-icon-css hosted at https://cdnjs.com/libraries/flag-icon-css/3.4.1 in order to improve performances and remove cookies
- removed cookie bar
- improved offline page
- remove colors from callsing search resoults table
- added popover on mobile
- added monitor.sh in order to monitor your system
- added connected nodes in plots page (renamed as "plots and stats")
- added hour / band qso plot
- improved qso per month plot
- added plot trend
- improved logging
- insert bootstrap icons
- improved footer
- added "Announced Dx Operation" integration with ng3k website 
- used bootstrap icons instead of custom icons
- migrated to last jquery version 3.6.0
___
04/10/2020: 1.2.2
- Added config.sh utilty in script folder, in order to avoid edit manually config.json
- fixex menu on callsign page
___
21/09/2020: 1.2.1
- Added country column (only on desktop version)
- Added external configurable menu
- Renamed json.config.example json.config.template
- Added code of conduct and issue templates
___
08/09/2020: 1.2    
- Modified cookies.html in order to insert dinamically the host name (instead of dxcluster.iu1bobw.it)
- Removed sitemap.xml from git
- updated jquery version to 3.5.1
- added callsign search
- made flags responsive
- some little changes on meta tag and pages descriptions
- fixed day on datas 
___
08/09/2020: 1.1.4
- Fixed menu on cookies and plots
___
08/09/2020: 1.1.3
- pretty print html pages
- removed horizontal scrollbar 
- fixed icon apple not found
___
04/09/2020: 1.1.2
- Fix on continents.cfg
- minor changes on html tags
___
20/06/2020: 1.1.1
- managed plot refresh
___
16/06/2020: 1.1
- updated plots page in order to not cache images
___
02/06/2020: 1.0
- added cookie bar
- added cookie policy
- added nav bar
- added plots
___
08/03/2020: beta release
