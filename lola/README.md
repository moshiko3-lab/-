# Lola Burger POS: demo

A clickable demo for the restaurant's owner. No server, no real payments, no DGI invoices. Changes stay in the browser that made them.

- `core.js` money, kitchen and register rules (whole cents, no DOM). Test: `node lola/test_core.js`
- `data.js` sample menu and orders. Only the names Smash Burger and Francesa are real.
- `text.js` all wording, Spanish and English
- `app.js`, `style.css`, `index.html` the screens

Open with `python3 -m http.server` inside `lola/`. This folder is not part of the SHOKOGI site and its publish step doesn't include it.

Not built yet: shared database, staff logins, automatic kitchen printing, DGI invoices.

## Photo version

`fotos.html` is the same demo with a picture on every sample product (`img/<product id>.jpg`). The pictures are AI-generated illustrations, not the real dishes; replace the files with real photos under the same names.
