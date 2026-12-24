# news.acantor.me

Cybersecurity news, built with [Glance](https://github.com/glanceapp/glance).
GitHub Actions runs Glance every 15 minutes, saves the pages as static files and publishes them to GitHub Pages.

- `glance.yml`: feeds, layout, theme and the Sources page (update its list when you change a feed)
- `build.py`: runs Glance once and saves the result to `dist/`
- `assets/`: tab icon and custom CSS

Test locally: `python build.py <path to glance binary>`

GitHub pauses scheduled workflows after 60 days without repo activity. Re-enable it from the Actions tab.
