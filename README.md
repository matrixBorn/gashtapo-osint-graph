# گشتاپو

[فارسی](#فارسی) · [English](#english)

## فارسی

گشتاپو یک ابزار ماژولار و آفلاین برای تحلیل گراف تعامل‌هاست. ورودی اصلی CSV یا JSON است و برنامه فقط داده‌های عمومی یا داده‌هایی را پردازش می‌کند که کاربر اجازهٔ دسترسی و پردازش آن‌ها را دارد. هیچ اتصال زنده‌ای به X/Twitter، Telegram، Instagram، Facebook، Reddit یا وب‌سایت‌های دیگر پیاده‌سازی نشده است.

امتیازهای PageRank و Betweenness، مسیرهای محاسبه‌شده و اجتماع‌های Louvain فقط توصیف ریاضی دادهٔ ورودی‌اند؛ آن‌ها هویت، سوءنیت یا واقعی‌بودن رابطه را اثبات نمی‌کنند. شناسه‌ها با پیشوند پلتفرم نگه داشته می‌شوند و برنامه حساب‌های پلتفرم‌های مختلف را خودکار به یک شخص نسبت نمی‌دهد.

## نصب

به Python 3.11 یا جدیدتر نیاز است:

```bash
python -m pip install -r requirements.txt
```

یا نصب ابزار به‌عنوان بستهٔ Python با فرمان `gashtapo`:

```bash
python -m pip install .
```

برای قابلیت اختیاری رسم نمودار:

```bash
python -m pip install -r requirements-optional.txt
```

در نصب بسته، همین قابلیت با `python -m pip install ".[plot]"` فعال می‌شود.

## طرح داده

هر رکورد یک تعامل با فیلدهای زیر است:

| فیلد | توضیح |
| --- | --- |
| `source` | شناسهٔ مبدأ؛ شناسهٔ ساده با مقدار `platform` پیشوند می‌گیرد یا می‌توان `platform:public_id` نوشت. |
| `target` | شناسهٔ مقصد با همان قاعدهٔ `source`. |
| `platform` | پلتفرم منبع رکورد؛ به حروف کوچک تبدیل می‌شود. |
| `relation` | نوع تعامل، مانند `mentions` یا `links_to`. |
| `timestamp` | زمان ISO-8601؛ زمان بدون منطقهٔ زمانی UTC فرض می‌شود. |
| `weight` | شدت نامنفی تعامل. مقدار نامعتبر یا منفی باعث رد ورودی می‌شود. |
| `source_url` | نشانی منبع؛ خالی‌بودن آن پذیرفته می‌شود اما هشدار کیفیت داده می‌دهد. |

JSON می‌تواند فهرستی از رکوردها یا شیئی با کلید `interactions` داشته باشد. CSV باید همین نام ستون‌ها را داشته باشد؛ `source_url` را می‌توان خالی گذاشت. نمونهٔ ساختگی در [sample.json](sample.json) آمده است.

شناسهٔ ساده مانند `user1` در رکوردی با `platform: reddit` به `reddit:user1` تبدیل می‌شود. شناسهٔ صریح `telegram:channel1` همان‌طور حفظ می‌شود، حتی اگر فیلد پلتفرم رکورد `reddit` باشد. این امکان فقط برای نمایش تعامل صریح بین‌پلتفرمی است و به‌معنای تطبیق هویت نیست.

### نام مستعار محلی گره‌ها

برای نگهداری برچسب‌های دستی در یک فایل JSON محلی، از دستورهای زیر استفاده کنید:

```bash
python -m osint_graph.cli profile set --file results/aliases.json --node reddit:user1 --alias "گره یک"
python -m osint_graph.cli profile list --file results/aliases.json
python -m osint_graph.cli profile remove --file results/aliases.json --node reddit:user1
python -m osint_graph.cli analyze --input sample.json --profile results/aliases.json --algorithm pagerank
python -m osint_graph.cli path --input sample.json --source reddit:user1 --target telegram:channel1 --profile results/aliases.json
```

هر نام مستعار فقط به شناسهٔ کامل همان گره مانند `reddit:user1` متصل می‌شود؛ بنابراین `reddit:user1` و `telegram:user1` جدا می‌مانند و هیچ ادغام یا ادعای هویتی رخ نمی‌دهد. نام مستعار در امتیازها اثری ندارد. گزارش‌های JSON و CSV می‌توانند این برچسب‌ها را برای خوانایی نشان دهند؛ فایل نمودار همچنان شناسه‌های نمایشی مانند `N001` را به کار می‌برد. فایل پروفایل را محلی نگه دارید و در نام مستعار اطلاعات حساس ننویسید.

رکوردهای کاملاً یکسان پس از نرمال‌سازی فقط یک بار شمرده می‌شوند. تعامل‌های موازی با زمان، نوع رابطه یا منبع متفاوت باقی می‌مانند و شدت آن‌ها هنگام ساخت هر یال جهت‌دار با هم جمع می‌شود. فیلتر `--platform` مقدار فیلد پلتفرم همان رکورد را می‌سنجد؛ شناسهٔ پلتفرم گره‌ها را تغییر نمی‌دهد.

## الگوریتم‌ها و وزن‌ها

- **PageRank** روی گراف جهت‌دار اجرا می‌شود و شدت تجمیع‌شدهٔ یال را به‌عنوان وزن انتقال به کار می‌برد. شدت‌ها بر بیشترین شدت گراف تقسیم می‌شوند؛ این مقیاس‌گذاری مشترک امتیاز PageRank را تغییر نمی‌دهد و سرریز عددی را کاهش می‌دهد.
- **Betweenness centrality** روی گراف جهت‌دار اجرا می‌شود. هزینهٔ پایه `clamp(1 / intensity, 1e-12, 1e12)` است و برای محاسبه به میکروواحد صحیح تبدیل می‌شود: `max(1, round(cost * 1e6))`. این کار هزینه را مثبت نگه می‌دارد و از وزن شناور برای مسیرهای Betweenness پرهیز می‌کند. مقدار شدت صفر با بیشترین هزینه محاسبه می‌شود. `--betweenness-k N` نمونه‌گیری تقریبی با N گره را فعال می‌کند؛ بدون این گزینه محاسبه دقیق است.
- **Louvain** با `python-louvain` روی گراف بدون‌جهت انجام می‌شود. یال‌های موازی و دو جهت رفت‌وبرگشت بر اساس شدت جمع و سپس بر بیشترین شدت گراف تقسیم می‌شوند؛ خودحلقه‌ها و یال‌های با شدت صفر برای این الگوریتم حذف می‌شوند. گره‌های بدون یال مثبت در اجتماع تک‌عضوی قرار می‌گیرند.
- **Dijkstra** روی گراف جهت‌دار کار می‌کند و همان هزینهٔ محافظت‌شدهٔ `1 / شدت` را کمینه می‌کند؛ شدت زیاد هزینهٔ کمتر دارد. هزینه در الگوریتم به میکروواحد صحیح تبدیل می‌شود و صفرشدن شدت، تقسیم بر صفر ایجاد نمی‌کند و بیشترین هزینهٔ محدودشده می‌گیرد.

## دستورها

راهنمای کلی:

```bash
python -m osint_graph.cli --help
```

اعتبارسنجی ورودی:

```bash
python -m osint_graph.cli validate --input sample.json
```

اجرای همهٔ تحلیل‌ها و ذخیرهٔ JSON و CSV:

```bash
python -m osint_graph.cli analyze --input sample.json --output-dir results --algorithm all
```

فیلتر پلتفرم و الگوریتم:

```bash
python -m osint_graph.cli analyze --input sample.json --platform reddit --algorithm pagerank
```

اجرای چند الگوریتم یا Betweenness تقریبی:

```bash
python -m osint_graph.cli analyze --input sample.json --algorithm pagerank --algorithm louvain
python -m osint_graph.cli analyze --input sample.json --algorithm betweenness --betweenness-k 100
```

فیلتر رابطه و زمان:

```bash
python -m osint_graph.cli analyze --input sample.json --relation mentions --start-time 2025-02-01T00:00:00Z --end-time 2025-02-28T23:59:59Z --algorithm all
```

یافتن مسیر جهت‌دار:

```bash
python -m osint_graph.cli path --input sample.json --source reddit:user1 --target telegram:channel1
```

صادرکردن تعامل‌های نرمال‌شده:

```bash
python -m osint_graph.cli export --input sample.json --format csv --output results/interactions.csv
python -m osint_graph.cli export --input sample.json --format json --output results/interactions.json
```

برای نصب وابستگی‌های تست و اجرای آزمون‌ها:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

برای ساخت wheel و آرشیو منبع، ابتدا `python -m pip install build` و سپس `python -m build` را اجرا کنید.

گزینه‌های `--debug`، `--quiet` و `--no-color` برای همهٔ دستورها در دسترس‌اند. در حالت عادی، خطاهای ورودی به زبان ساده نمایش داده می‌شوند؛ `--debug` جزئیات فنی را اضافه می‌کند. پیام‌های پیشرفت به stderr می‌روند و در فایل‌های CSV/JSON نوشته نمی‌شوند. CSV با UTF-8 BOM ذخیره می‌شود تا در Excel متن فارسی درست باز شود.

تحلیل، فایل `report.json` و جدول `metrics.csv` می‌سازد. گزارش شامل فیلترها، تنظیمات الگوریتم، مدت اجرا، تعداد گره‌ها و یال‌ها و هشدارهای کیفیت داده است. ستون‌های provenance، نام فایل ورودی، پلتفرم‌ها، نوع رابطه و نشانی‌های منبع را کنار نتایج نگه می‌دارند. گزینهٔ `--draw` نمودار `graph.png` می‌سازد؛ برچسب گره‌ها مستعارند و شناسه، URL یا نوع رابطه روی تصویر نمایش داده نمی‌شود.

## حریم خصوصی و دسترسی

کلید API یا ماژول جمع‌آوری زنده‌ای در این بسته وجود ندارد. اگر در آینده منبع زنده‌ای افزوده شود، باید جداگانه، خاموش به‌صورت پیش‌فرض و تنها از API رسمی و مجاز استفاده کند. دورزدن ورود، CAPTCHA، محدودیت نرخ، تنظیمات حریم خصوصی یا کنترل دسترسی در دامنهٔ این ابزار نیست. دادهٔ حساس را در ورودی، لاگ یا نمودار قرار ندهید و داده را به حداقل لازم محدود کنید.

## English

Gashtapo is a modular, offline tool for analyzing interaction graphs from CSV or JSON files. Use it only with public data or data you are authorized to access and process. It has no live connectors for X/Twitter, Telegram, Instagram, Facebook, Reddit, or other websites.

PageRank and betweenness scores, shortest paths, and Louvain communities describe the structure of the supplied data. They do not prove identity, intent, or that a relationship is genuine. Node IDs keep their platform prefix; accounts on different platforms are never automatically matched to one person.

### Installation

Requires Python 3.11 or newer. Install runtime dependencies and run from a checkout:

```bash
python -m pip install -r requirements.txt
python -m osint_graph.cli --help
```

Or install Gashtapo as a Python package, which provides the `gashtapo` command:

```bash
python -m pip install .
gashtapo --help
```

Optional graph rendering:

```bash
python -m pip install -r requirements-optional.txt
# or, when installing the package:
python -m pip install ".[plot]"
```

### Input format

Each record describes one interaction with these fields:

| Field | Description |
| --- | --- |
| `source` | Source ID. A plain ID is prefixed with the record's `platform`; an explicit `platform:public_id` is preserved. |
| `target` | Target ID, following the same rule as `source`. |
| `platform` | Platform associated with the record; normalized to lowercase. |
| `relation` | Interaction type, such as `mentions` or `links_to`. |
| `timestamp` | ISO-8601 timestamp. A timestamp without a timezone is treated as UTC. |
| `weight` | Non-negative interaction intensity. Invalid or negative values are rejected. |
| `source_url` | Source URL. It may be empty, with a data-quality warning. |

JSON accepts a list of records or an object with an `interactions` key. CSV uses the same column names. A synthetic example is provided in [sample.json](sample.json).

An ID such as `user1` on a record whose platform is `reddit` becomes `reddit:user1`. An explicit ID such as `telegram:channel1` remains unchanged, even if the record's platform field is `reddit`. This represents an explicitly supplied cross-platform interaction; it does not match identities.

Exact duplicate records are counted once after normalization. Parallel interactions with different timestamps, relations, or sources remain separate and their intensities are summed when each directed edge is built. The `--platform` filter checks the record's platform field; it does not alter node IDs.

### Local node aliases

Store manually assigned labels in a local JSON profile:

```bash
python -m osint_graph.cli profile set --file results/aliases.json --node reddit:user1 --alias "Node one"
python -m osint_graph.cli profile list --file results/aliases.json
python -m osint_graph.cli profile remove --file results/aliases.json --node reddit:user1
python -m osint_graph.cli analyze --input sample.json --profile results/aliases.json --algorithm pagerank
python -m osint_graph.cli path --input sample.json --source reddit:user1 --target telegram:channel1 --profile results/aliases.json
```

Each alias belongs to one complete node ID. For example, `reddit:user1` and `telegram:user1` remain separate. Aliases do not affect calculations or imply an identity match. JSON and CSV reports can include aliases for readability; graph images continue to use pseudonymous labels such as `N001`. Keep the profile local and do not put sensitive information in aliases.

### Algorithms and weights

- **PageRank** runs on the directed graph and uses aggregated interaction intensity as transition weight. Intensities are divided by the graph-wide maximum, which preserves the ranking scale while reducing numeric overflow.
- **Betweenness centrality** runs on the directed graph and interprets edge weights as costs. The base cost is `clamp(1 / intensity, 1e-12, 1e12)`, converted to positive integer micro-units with `max(1, round(cost * 1e6))`. Zero intensity receives the maximum bounded cost. Use `--betweenness-k N` for approximate sampling; without it, the calculation is exact.
- **Louvain** uses `python-louvain` on an undirected graph. Parallel and reciprocal interaction strengths are summed, then divided by the graph-wide maximum. Self-loops and zero-strength edges are excluded; nodes without positive edges form singleton communities.
- **Dijkstra** runs on the directed graph and minimizes the same protected `1 / intensity` cost. Higher intensity therefore means lower path cost. Zero intensity never causes division by zero and receives the maximum bounded cost.

### CLI examples

```bash
python -m osint_graph.cli --help
python -m osint_graph.cli validate --input sample.json
python -m osint_graph.cli analyze --input sample.json --output-dir results --algorithm all
python -m osint_graph.cli analyze --input sample.json --platform reddit --algorithm pagerank
python -m osint_graph.cli analyze --input sample.json --relation mentions --start-time 2025-02-01T00:00:00Z --end-time 2025-02-28T23:59:59Z --algorithm all
python -m osint_graph.cli path --input sample.json --source reddit:user1 --target telegram:channel1
python -m osint_graph.cli export --input sample.json --format csv --output results/interactions.csv
python -m osint_graph.cli export --input sample.json --format json --output results/interactions.json
```

Analysis writes `report.json` and `metrics.csv`, including filters, algorithm settings, runtime, node and edge counts, provenance, and data-quality warnings. `--draw` saves `graph.png`; node IDs, source URLs, and relation labels are omitted from the image. `--debug`, `--quiet`, and `--no-color` are available across commands. Progress messages go to stderr and are not mixed into CSV or JSON output.

Install test dependencies and run the suite:

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Build a wheel and source archive:

```bash
python -m pip install build
python -m build
```

### Privacy and access

This package contains no API keys or live data-collection modules. Any future live source must be separate, disabled by default, and use only official, authorized APIs. Do not bypass login, CAPTCHAs, rate limits, privacy settings, or access controls. Minimize data and keep sensitive information out of inputs, logs, aliases, and graph images.

