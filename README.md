# YouTube → iPhone 通知

新着動画やライブ開始を iPhone に通知します。通知から X の投稿画面を開けますが、自動投稿は行いません。

## 確認間隔

定期確認の設定は `.github/workflows/youtube-to-x.yml` の `schedule` で管理します。現在の cron は `*/15 * * * *` です。GitHub Actions の起動が遅れても、起動したジョブは時刻だけを理由に確認をスキップしません。GitHub 側の混雑で予定どおり起動しない場合があるため、15分以内の通知を保証するものではありません。

手動の「Run workflow」で通常の確認を行えます。`test_notification: true` は YouTube を確認せず、実際に iPhone へテスト通知を送るモードです。

## 通知の設定

`config.json` で `normal_post_template`、`live_post_template`、`hashtags`、各通知のタイトルを編集できます。テンプレートには `{title}` と `{url}` を残してください。

GitHub Repository secrets は `YOUTUBE_API_KEY`、`YOUTUBE_CHANNEL_ID`、`NTFY_TOPIC` を使用します。

## 通知履歴とテスト

既存の `state.json` は上書きしないでください。通知済みの履歴を保持します。

`python -m unittest discover -s tests -v` で回帰テストを実行できます。外部通信と実通知は行わず、一時ファイルだけを使います。
