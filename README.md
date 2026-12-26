# Live prices: a small job that runs once an hour

poe.ninja asks apps not to call it from people's phones, so one job asks it and writes one small file. The app reads that file.
Without this the app works as well: items show search buttons instead of prices.

## Set it up on GitHub (free)

1. Make a new **public** repository in the owner's account, for example `poe2-prices`. Public, because the app reads the file without signing in. It holds prices only.
2. Put `prices.py`, this file and the folder `.github` into it, on the main branch.
3. Open **Actions**, choose **prices**, tap **Run workflow**. After about a minute there is a branch `prices` with `prices.json` in it.
4. The address is `https://raw.githubusercontent.com/<owner>/poe2-prices/prices/prices.json`.
5. Either build it into the app: put `<script>window.PRICE_SRC="<address>"</script>` right after `<head>` in `assets/index.html`. Or paste it on the phone: tap a unique, then **Set up prices**.

If the repository's settings forbid it, allow it under Settings, Actions, General, Workflow permissions: **Read and write**.
GitHub can pause hourly jobs in a repository where nothing else happens for about two months. If prices get old, open **Actions** and switch the job on again.

## Or run it on a machine of your own

`CONTACT="<your address or repository>" OUT=/path/prices.json python3 prices.py` once an hour from cron, and publish the file at an `https` address that sends
`Access-Control-Allow-Origin: *`.

## Good to know

- It takes the current softcore league by itself. For another league, set the repository variable `LEAGUE`, for example `HC Conquerors of Wraeclast`.
- It asks about 16 pages, one after the other, with a pause between them. Do not run it more often than once an hour: PoE2 numbers do not change faster.
- If a page cannot be read, its last prices stay. If poe.ninja refuses, the job stops and the old file stays.
