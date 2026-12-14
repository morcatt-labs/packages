# Morcatt Labs packages

One package source for every Morcatt Labs app for Synology DSM. Add it once, and every app appears in Package Center under **Community**, with updates.

## Add it to DSM

1. Open **Package Center → Settings → Package Sources** and choose **Add**.
2. Name it `Morcatt Labs` and enter this location:
   ```text
   https://morcatt-labs.github.io/packages/
   ```
   If DSM doesn't accept it, use `https://morcatt-labs.github.io/packages/index.json`.
3. Choose **OK**, then open **Community** in Package Center.

DSM warns that these packages aren't from Synology. That's expected for every package that doesn't come from Synology. DSM checks package sources about once a day; the refresh button in Package Center checks right away.

## Apps

| App | What it does |
|---|---|
| [Cattport](https://github.com/morcatt-labs/cattport) | Your Docker services and links as tiles in the DSM menu |
| [Perestroika](https://github.com/morcatt-labs/perestroika) | A docker-compose.yml for every container in Container Manager |

## How it works

- `apps.json` lists the apps' repositories. Each app is published from the newest GitHub release that has a `.spk` file, betas included.
- A GitHub Action runs `build.py` every hour and when `main` changes. It copies each `.spk` and its icons to GitHub Pages and writes the catalog DSM reads. It publishes only when something changed.
- "What's new" comes from the release notes' lists, with each point numbered and on its own line (plain line breaks, since Package Center drops HTML from other sources): a line ending in `:` just before a list becomes its heading, and a heading that starts with "Plus" (a recap of older versions) is left out. The download count is the number of `.spk` downloads from GitHub Releases.

To add an app, add its repository to `apps.json`. Nothing changes for people who already added this source.

```bash
python3 -m unittest test_build
python3 build.py site
```

## License

© 2026 Morcatt Labs. The code is licensed under the GNU GPL version 3, see [LICENSE](LICENSE). App names and logos are not covered by that license.

Synology and DSM are trademarks of Synology Inc. Morcatt Labs isn't affiliated with or endorsed by Synology.
