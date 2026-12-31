# GRC Threat Intelligence for Slack

This is a Slack-native, source-linked intelligence briefing. It uses the existing incident collection job as a backend, but the Canvas contains no links to the public directory, no site attribution, and no personal branding. Only original reporting and primary disclosures are linked.

## Before enabling

Use a new, dedicated threat-intelligence channel canvas. The publisher replaces the entire canvas body on a successful edit; do not connect it to a canvas that contains manually maintained material. Members can discuss incidents in the channel's Messages tab.

1. In the club Slack workspace, open the target channel, click the plus in its header, and create or add a channel Canvas. Name it **GRC Threat Intelligence**. If appropriate, set it to show by default. A workspace admin may need to allow apps or API access.
2. Open [Slack app management](https://api.slack.com/apps), choose **Create New App**, select **From an app manifest**, and select the intended workspace. Import the contents of [app-manifest.yaml](app-manifest.yaml). The only requested OAuth scope is `canvases:write` (bot). It cannot read or post channel messages.
3. Install the app, or request approval from an authorized workspace administrator. Add the app to the intended channel if necessary. It must have write access to the dedicated Canvas.
4. In Slack, copy the dedicated Canvas link and use the canvas file ID (usually starts with F). Confirm that it is the Canvas that will be fully managed by this integration. The OAuth & Permissions page contains the Bot User OAuth Token after successful installation.
5. In GitHub repository Settings → Secrets and variables → Actions, add repository secrets:
   - `SLACK_BOT_TOKEN`: the Slack app's bot token. Never commit it, paste it in chats, or put it in a workflow input.
   - `SLACK_CANVAS_ID`: the dedicated Canvas file ID.
6. Under Actions → Variables, add the repository variable `SLACK_CANVAS_ENABLED` with value `true` only after confirming the workspace, Canvas ID, and write permission.
7. Open Actions → **Publish Slack threat intelligence canvas** → Run workflow → choose **preview**. Check the Job summary. This mode makes no Slack requests. Then choose **publish** to perform the first authorized Canvas edit. Verify in Slack. Choose **force** only if a dedicated managed Canvas needs an explicit re-publication.

The workflow is disabled for automatic publication until the repository variable is set to true. The preview is available without credentials.

## What it publishes

- Up to 10 incidents from the last 14 days, ordered by business significance.
- Confirmation status, report date, short summary when available, GRC relevance, and up to two original sources.
- A scoring explanation and latest successful feed date with source coverage.
- An in-place update only when the content changes.

The existing threat intelligence collection workflow runs every four hours; the Canvas sync runs after that workflow succeeds. GitHub can delay schedules. If collection fails entirely, the previous dated snapshot remains in use. If a Slack edit fails, no success fingerprint is saved and a later run can retry.

The publisher calls only `canvases.edit`; it has no channel-posting or message-reading permissions. Slack itself may display Canvas update notifications, depending on workspace settings. Workspace owners/admins can manage these in [Canvas settings](https://slack.com/help/articles/33536064287891-Manage-canvas-settings-in-Slack). Do not disable workspace-wide notifications without appropriate approval.

The only committed publication state is a SHA-256 content fingerprint. No token, workspace ID, Canvas ID, member information, or Slack messages are stored in the repository. The public site may redeploy when the fingerprint changes, but it is not linked from the Canvas.

To pause, set `SLACK_CANVAS_ENABLED` to `false` or remove the repository variable. To disconnect entirely, revoke the app's token in Slack and remove the GitHub secrets. To change Canvas, verify the new dedicated file ID and replace the corresponding secret.

## Local testing

```sh
python3 scripts/publish_slack_canvas.py --preview
python3 -m unittest discover -s tests -p 'test_publish_slack_canvas.py' -v
```

The tested local preview requires no Slack account. Live delivery requires approved workspace access and may depend on the Slack plan.

Docs: [Canvas API](https://docs.slack.dev/reference/methods/canvases.edit/), [channel Canvas setup](https://slack.com/help/articles/203950418-Use-a-canvas-in-Slack), [GitHub Actions secrets](https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets).
