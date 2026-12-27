# Dashboard

The dashboard renders `data.json` only; it is never the source of training observations. Missing values stay unavailable. The starter `sample-data.json` is fictional and should be clearly labeled. Themes: terminal, editorial, coach-card and track. View the [course](https://courses.benbattles.co/athlete-os/index.html) or ask local Code to serve the chosen sample theme.

For private local use from the repository root, serve the dashboard directory on loopback only:

```sh
python3 -m http.server 8768 --bind 127.0.0.1 --directory dashboard
```

Open `http://127.0.0.1:8768/themes/terminal/` (or another theme). Stop the server when done. Double-clicking a file may hit browser restrictions. The Project-only path does not automatically have this local viewer.

Do not publish real health data as a static site. A private GitHub repo or personal Vercel account does not make a production URL private. Any future hosted dashboard with real data needs independently verified authentication for every page and JSON endpoint using synthetic data before real publication. No hosting is part of this course.

Ask Claude to reconcile actual date, source, volume totals and units with your provider before relying on the display. Display sample mode until a real-data run is verified. No current recovery observation means unavailable; cached history is not current recovery. Optional look/feel customization belongs in your private theme `custom.css`, not the tracked source. Logs, dashboard JSON and other generated files remain gitignored.
