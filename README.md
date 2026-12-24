# news.acantor.me

Cybersecurity news, built with [Glance](https://github.com/glanceapp/glance).
Every 15 minutes a Cloudflare Worker starts a GitHub Actions run, which runs Glance, saves the pages as static files and publishes them to GitHub Pages.

- `glance.yml`: feeds, layout, theme and the Sources page (update its list when you change a feed)
- `build.py`: runs Glance once and saves the result to `dist/`
- `assets/`: tab icon and custom CSS
- `refresh-worker.js`: the Cloudflare Worker that starts each refresh

Test locally: `python build.py <path to glance binary>`

If refreshes stop, check whether the Worker's `GITHUB_TOKEN` has expired. GitHub's own `schedule` trigger never fired for this repo, hence the Worker.
