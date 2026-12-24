// Cloudflare Worker: starts the "Refresh news" workflow on a cron trigger (*/15 * * * *).
// Needs a secret named GITHUB_TOKEN: a fine-grained token for this repo only, with Actions read and write.
export default {
  async scheduled(event, env) {
    const res = await fetch("https://api.github.com/repos/alex-cantor/news/actions/workflows/deploy.yml/dispatches", {
      method: "POST",
      headers: {
        Accept: "application/vnd.github+json",
        Authorization: `Bearer ${env.GITHUB_TOKEN}`,
        "User-Agent": "news-refresh", // GitHub rejects requests without one
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify({ ref: "main" }),
    });
    if (!res.ok) throw new Error(`GitHub said ${res.status}: ${await res.text()}`);
  },
};
