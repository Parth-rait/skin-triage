# Running the skin-triage tests on the Plaksha cluster

Thank you for running this for us. You don't need to know the project. It takes about 10 minutes of your time, plus waiting for the jobs.

**What it does:** runs our automated tests on the cluster's CPUs and packs the logs for you to send back. It uses no GPU, trains nothing and contains no patient images.

## Before you start

- You need a Plaksha cluster login that can use the `general` account.
- Copy `skin-triage-cluster-kit.zip` to your home folder on the cluster, in whatever way you normally copy files.

## Steps

Run these on the cluster's login node.

**1. Unzip the kit and start it.**

```bash
cd ~ && unzip skin-triage-cluster-kit.zip && cd skin-triage-cluster-kit && bash start.sh
```

It checks the files, unpacks the code, downloads Python packages if you need them (about 185 MB) and submits one or two jobs. At the end it prints two commands. Keep them.

**2. Wait for the jobs to finish.** This lists your jobs. When the `triage-handoff` ones have gone, they are finished.

```bash
squeue -u $USER
```

The tests took about 6 minutes in an earlier run. The queue may take longer.

**3. Pack the results.** Run the `collect.sh` command that step 1 printed. It looks like this:

```bash
bash ~/skin-triage-cluster-kit/collect.sh ~/skin-triage-run/handoff-DATE-TIME
```

**4. Send back the `.tar.gz` file** whose path it prints.

## Please

- **Send the results even if something failed.** A failure is useful to us.
- **Don't edit the scripts or the code to make a test pass.** Tell us what happened instead.
- **Don't run the tests directly on the login node.** The scripts submit them as jobs.
- **Don't share the kit.** The code is in a private repository.

## What it creates

| Where | What |
|---|---|
| `~/skin-triage-run/handoff-DATE-TIME/` | Logs only, a few files |
| `/scratch/$USER/triage/` | The code, the downloaded packages and, if you didn't already have it, a Python environment |

The scripts delete nothing. Once we confirm that we have the results, you can remove the `handoff-` folders yourself.

## If something goes wrong

| You see | What to do |
|---|---|
| `STOPPED: ...` | Send us that line |
| `Invalid account` or `Invalid partition` | Your login can't use `general` or `rtx`. Tell us; don't switch to another account |
| A job waits a long time | Normal when the cluster is busy. Leave it queued |
| `test-real: NOT RUN` in the summary | Expected unless you hold the project's data. Nothing to fix |
| Anything else | Run `bash ~/skin-triage-cluster-kit/collect.sh` with the "Log folder" that step 1 printed, and send the file |
