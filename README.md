# Reels machine (безкоштовно, без ШІ)

Щодня о 10:00 (Київ) бере найновіший ще не використаний рілс з Instagram,
робить з нього N варіантів і викладає як **пробні рілси** через офіційний Instagram API.

- `projects/<назва>/config.json` — Instagram ID, скільки варіантів на день, кольори
- `projects/<назва>/hooks.txt` — банк хуків (по одному на рядок)
- `projects/<назва>/state.json` — що вже використано (машина оновлює сама)
- Секрет `IG_TOKEN_<НАЗВА>` у Settings → Secrets → Actions — безстроковий токен системного користувача Meta

Формати: full · short (15 с, найгучніший шматок) · punch_first (фінал на початок) · zoom_fast (×1.1 + зум) · title_card (заставка з хуком).

Ручний запуск: Actions → reels-machine → Run workflow.
