# KL 線引き表（無人実行の可否・承認・確認の正本）

作成: 2026-11-29（案件B、ユーザー承認済み。指示 2026-11-29-004）
`2026-11-29-001_items5-8.md` の項目5・8の表を元に作成した。LW の `team/autonomy_boundary.md` の構成との対応は、今回の無人実行では読んでおらず未確認（要確認4）。
根拠: 棚卸し（`handoff/results/2026-11-29-001.md`）、項目5・8の確認（`2026-11-29-001_items5-8.md`）、案件Aの実装（`2026-11-29-002.md`）、repos.json の変更（`2026-11-29-003.md` の「反映」節）、CLAUDE.md・`kl-new.md`・`kl-upload.md` の現行ルール。
**事実が結果ファイルから確認できない点は「要確認」と書く。** repos.json の現物は無人実行から読めないため、下の「無人実行」の表は 2026-11-29-003 の記録（セッション実施分）の転記で、現物との照合はしていない。（`kl_qa_gate.py` の行だけは、2026-11-29-006 で現物の差分を確認した。）
この表に反映すべき変更（repos.json・手順書・スクリプトの許可）があるときは、この表も同時に更新する。

## 1. 無人実行（ポーラー）の可否

無人実行の対象は、開発・仕様変更・調査・集計のみ（2026-11-06、ユーザー決定）。動画の制作（/kl-new）とアップロードは無人では行わない（制作は対話セッション、公開はセッションで人が行う）。

| 区分 | 内容 | 根拠 |
|---|---|---|
| 実行を許可する python | 36本（`kl_*` 34本＋`team_log.py`・`team_stats.py`）。`kl_*` の内訳は個別17本: `kl_news_scan.py`、`kl_slate.py`、`kl_dialogue.py`、`kl_motion.py`、`kl_build_site.py`、`kl_analytics_report.py`、`kl_yt_download_reports.py`、`kl_search_stats.py`、`kl_search_stats_selftest.py`、`kl_gemini_model_selftest.py`、`kl_list_models.py`、`kl_prior_art_scope_selftest.py`、`kl_light_compare.py`、`kl_noise_compare.py`、`kl_thinking_compare.py`、`kl_prelim_measure.py`、`kl_series_hits.py`／診断7本: `kl_diag_buzz_foreign.py`、`kl_diag_nhk_feeds.py`、`kl_diag_nhk_politics.py`、`kl_diag_repeat.py`、`kl_diag_series.py`、`kl_diag_series_queries.py`、`kl_diag_youtube_api.py`／試験10本: `kl_test_buzz_foreign.py`、`kl_test_news_repeat.py`、`kl_test_news_repeat_replay.py`、`kl_test_nhk_politics.py`、`kl_test_primary_recheck.py`、`kl_test_prior_art.py`、`kl_test_series_funnel.py`、`kl_test_series_priority.py`、`kl_test_wildcard.py`、`kl_test_yt_gap.py` | 2026-11-29-003。`kl_*` の一括指定をやめて列挙へ変更。新しい `kl_diag_*`・`kl_test_*` を含め、列挙に足すまで無人では実行できない |
| QA ゲート（`kl_qa_gate.py`）の参照系 | 許可は `python3 kl_qa_gate.py selftest` と `python3 kl_qa_gate.py show` の2つの形だけ（allow_bash。引数を足した形は不可）。停止の解除（`reset`）と免除（`accept`）は許可していない（編集長かなるさんの判断で、対話セッションで実行） | 2026-11-29-006（ユーザー承認。repos.json は同日なるさんが端末で反映し、セッションで差分を確認）。無人での実効は未確認 |
| 実行を拒否する python（10本） | 拒否は計10本: `kl_sns_up.py`、`kl_playlists.py`、`kl_comment_reply.py`、`kl_reschedule.py`、`kl_yt_reporting_auth.py`、`kl_yt_reporting_job.py`、`kl_bgm_credit_audit.py`（公開済み概要欄の更新）、`kl_cast_video.py`（Veo 課金）、`kl_related_auto.py`（Chrome 操作）、`kl_upload_guard.py`（承認トークンの発行） | 2026-11-29-003（旧6本＋追加4本） |
| 列挙に入っていない（＝無人では実行不可）の主なもの | 制作系（画像・音声・動画・テロップ・BGM・立ち絵・格納）、公開・承認・Chrome 系、外部へ送るもの（`kl_title_check.py` は #cc-reports へ投稿）、`kl_report.py`・`kl_stop_check.py`（対話セッション用）、論文起点の選定（`kl_paper_*`・`kl_concern_select.py` など） | 2026-11-29-003。必要になれば1行で足せる |
| 編集を禁止する範囲（deny_edit） | `CLAUDE.md`、`.claude/**`、`.claude/settings*.json`、`kl_sns_up.py`、`kl_upload_guard.py`、`.upload_approvals/**` | 2026-11-29-003 |
| 編集禁止に入れていないもの | `episodes/*.json`（`upload_state` を含む。開発で編集が要るため。無人のアップロードは拒否、記録はトークン側にもある） | 2026-11-29-003 |
| 手順書・担当定義の書き込み許可（extra_paths）との関係 | `.claude/commands`・`.claude/agents` は extra_paths に残っている。deny_edit が優先する想定だが、**効くかは未確認**（追加指示文の自動生成部分には「書き込み可」と出る） | 2026-11-29-003「残る限界」。**要確認** |
| 開発作業の許可範囲 | リポジトリ外は `~/Desktop/kagaku-life` と Google Drive の Kagaku-Life のみ。Web は読み取りのみ。`~/.claude/projects` は読み取りのみ（extra_prompt）。強制 push・`git add -A` は拒否（ポーラーが拒否。items5-8）。リポジトリ内の読み書きと git の pull/add/commit/push は、起動指示の自動生成部分による（現物は未照合＝要確認） | 2026-11-29-003（extra_prompt）、2026-11-29-001_items5-8 |
| 課金 | 開発・調査・集計のための、許可されたスクリプトの実行は、外部 API の利用による課金を含めて許可 | 2026-11-29-003（extra_prompt） |
| 無人の結果の閉じ方 | kl-manager の最終判定が「完成」なら「結果：完了」。「要修正」「要確認」のときは完了と書かない。結果に「公開（アップロード）はセッションで実施」と明記 | 2026-11-05（開発作業にも準用）。extra_prompt |
| launchd | `~/Library/LaunchAgents/com.andante.*` と `com.naru.*` の plist のみ（バックアップ・plutil -lint・launchctl の print/bootout/bootstrap。`gui/503` 宛て） | 2026-11-15 |
| 実際に拒否が効くかの確認 | **未確認**。ポーラーの dry-run は許可リストを組み立てる前に終わるため、次の無人案件のログで確認する | 2026-11-29-003。**要確認** |

### 無人実行に残る限界
- （2026-11-29-003）許可されたスクリプト自体はリポジトリ内で編集でき、編集して実行できる。同名モジュールを新しく置いて、許可スクリプトの import で読ませる形も残る（LW・SC の列挙方式にも編集の余地がある）。
- （2026-11-29-003）extra_paths の `/Users/claude/.claude/projects` は、指示文では読み取りのみだが、許可の設定上は編集もできる。
- （2026-11-29-002）`kl_reschedule.py` は承認トークン無しで公開日時を変えられる（セッション側。無人は拒否）。
- （2026-11-29-001_items5-8。現行の `kl_sns_up.py` に `HANDOFF_` 検査が無いことは kl-manager が grep で確認）無人拒否を補強するスクリプト側の検査（LW の `sns_up.py` に当たるもの）は KL には無い。
- 許可リストには `kl_dialogue.py`・`kl_motion.py`・`kl_slate.py`・`kl_news_scan.py` があり、制作の一部工程は無人でも実行できる（開発・集計用途）。
- extra_prompt の文中で「実行できない」と名指しされているのは旧6本のまま。追加4本は deny_scripts 側だけにある。
- 項目8の他の設定（2026-11-29-001_items5-8）: `timeout_min=240`、`final_judge_agent=kl-manager`、`upload_allow_bash` 無し（無人のアップロードは不可）、`chrome_auto_start=true`。

## 2. 承認ゲートとアップロードトークン（案件A、2026-11-29）

| 項目 | 内容 |
|---|---|
| 承認の形 | Muse の `event=user_approval`。`upload=yes` が付き、`re` が待機中の `needs_decision` を指し、`answer` が動画の OK を示すときだけ、同じセッションが `kl-upload` を呼ぶ。`upload=yes` のない OK は動画の OK だけ。直しの指摘を含む／セッションが閉じていて取り込めなかったときは起動しない（`kl-new.md` 90行付近） |
| トークンの発行 | 承認を取り込んだ後、セッションで `python3 kl_upload_guard.py issue --episode kl{NNN} --case kl{NNN} --re <承認ポストの ts> --publish-mode <auto\|now\|"日時">` |
| トークンの置き場 | `.upload_approvals/{ep}.json`（git 管理外）。無人では編集不可・`kl_upload_guard.py` は実行不可 |
| `kl_sns_up.py` の検証 | YouTube に接続する前に、対象回（episode・case）、動画の指紋（本編・Shorts・サムネイルと、タイトル・概要・タグ・Shorts 概要の元データの sha256）、有効期限（既定24時間）、1回限り（完了で consumed。途中失敗の in_progress だけ同じトークンで再開可）、公開方法の一致を検証。ロック内でも再検証 |
| 公開日時 | 過去・5分以内は拒否。書式誤りは送信前に拒否 |
| 二重アップロード防止 | 排他ロック（`.upload_approvals/{ep}.lock`）、送信直前の `upload_state.*_started_at`、完了直後の `main_id`／`shorts_id` の先書き（JSON とトークンの両方）。上がった分は再実行で飛ばす。両ID記録済みも拒否。JSON が巻き戻ってもトークン側の記録との食い違いで拒否。`youtube_url` のみ記録の回は拒否 |
| 初回の運用 | セッションで `--dry-run` を通してから、人の立ち会いで実アップロード（必須） |
| 異常時 | ロック残り・「送信開始の記録あり・動画IDなし」・両ID記録後の後始末・正当な再アップロードは、人が確認して対応（`kl-upload.md` 85行付近） |
| 限界 | `issue` は approval-watch の結果ファイルと照合していない（`--re` は検証されない自由記述で、トークンに署名は無い）。偽造を実際に防ぐのは無人実行の権限設定（上の表）。指紋は発行時点のもの。統合経路（ロック内の再検証・再開・先書き）は**実アップロードでは未試験**。管理担当の3回目の判定は未取得（2026-11-29-002） |

## 3. セッションのみ（制作・アップロード）

| 工程 | 区分 | 根拠・機械的な止め |
|---|---|---|
| ネタ選定（STEP 1）と問い（STEP 1.5）の決定 | **ネタ選定は2026-12-29から、問いは kl069 から編集長 kl-manager が決定**（2026-12-09決定、問いは2026-12-10に前倒し）。それまではユーザーが選び、編集長は予測と「私なら選ぶ案」の記録のみ。例外（編集長が決めずユーザーに確認する範囲）は第4節 | 手順は `kl-new.md` STEP 1・1.5。記録は `kl_slate.py predict` |
| 台本・画像・音声・動画の制作（/kl-new） | 対話セッションのみ | 2026-11-06 方針。無人の許可リストに制作系スクリプトが無いため、画像・音声・動画などの制作系スクリプトは列挙に無く、止まる想定（実効は未確認。上の限界を参照。台本チェック等の一部は列挙にある） |
| 最終動画の確認 | 人の承認必須 | Muse の `user_approval`（`upload=yes` がアップロード承認） |
| 予約アップロード（`kl_sns_up.py`） | セッション。承認トークンが必須 | 無人は拒否。スクリプト側でも検証（上の表） |
| 予約変更（`kl_reschedule.py`）・再生リスト（`kl_playlists.py`） | セッション。人の承認の対象 | 無人は拒否。トークンによる再検証は無い |
| 公開済み動画の概要欄更新（`kl_bgm_credit_audit.py --fix --push`） | 公開済みの上書き＝人の承認 | 無人は拒否（2026-11-29-003 で追加）。トークン検証は無い |
| コメント返信（`kl_comment_reply.py`、`kl-upload` STEP 3.6） | **確認なし**（2026-11-17決定。`kl-new.md` も 2026-11-29 に統一、コミット a4226bc）。コメント内容に合わせて Claude が1件ずつ日本語で書く。返信文は kl-community が書く。動画の誤りの指摘・スパム・誹謗中傷は返信せず見送り、なるさんに報告（`kl-upload.md` 144〜147行）。できない場合は「未実施＋理由」と報告し、「要確認」とは書かない | 無人は拒否 |
| 固定コメント（STEP 3.7） | 編集長 kl-manager の OK で投稿（ユーザー承認は不要。2026-11-17）。投稿前に入力文の一致を確認 | 手順上の線引き |
| Shorts 関連動画（`kl_related_auto.py`） | Muse（クラウド）が自動設定 | 無人は拒否（2026-11-29-003 で追加）。`com.naru.kl-related-auto` は plist が残るが**未登録**（2026-11-29-001_items5-8。現状は未再確認＝**要確認**） |
| Chrome 操作（YouTube Studio など） | 制作専用 Chrome のみ（`CLAUDE.md` 497行付近）。普段使いの Chrome・ほかの macOS ユーザーの Chrome は使わない | 手順上の線引き。無人実行は Chrome 操作を許可されていない。画面ロック中は操作できず、結果に「要確認」の節が付く |
| Veo（`kl_cast_video.py`、課金） | 課金が大きい処理は人の承認 | 無人は拒否（2026-11-29-003 で追加） |
| Drive 格納・Desktop の削除 | 承認後に格納。アップロード後、Drive とのサイズ一致を確認したら Desktop を確認なしで削除（2026-11-03） | `kl-upload.md` 36行・250〜268行（STEP 7）に従う |

## 4. 確認が必要な操作（確認なしにやらないもの）

`kl-new.md` 81行付近の定義に従い、内容を示してなるさんに確認する。

| 操作 | 区分 | 備考 |
|---|---|---|
| YouTube へのアップロード・公開予約 | 確認が必要（Muse 経由の `upload=yes` の承認がこの確認に当たる） | トークンなしでは止まる |
| 外部への連絡 | 確認が必要 | 報告先の #cc-reports への投稿は対象外（制作の節目ごとに確認なしで投稿する） |
| 削除・上書き（公開済みの動画・サイトを含む） | 確認が必要 | 例外: アップロード後・Drive とのサイズ一致確認後の Desktop の削除は確認なし（`kl-upload.md` STEP 7） |
| CLAUDE.md・手順書・担当者の定義の変更 | 確認が必要 | 無人は deny_edit（`CLAUDE.md`・`.claude/**`）で編集不可（効くかは上の「要確認」） |
| 課金が大きい処理（大量の再生成など） | 確認が必要 | Veo は無人でも拒否 |
| 配慮が要る題材の問い（健康・医療（食を含む）、子ども・弱い立場の人、事故・死・災害、特定の会社・人への批判の形） | 確認が必要（編集長は決めず、ユーザーに確認する。2026-12-09決定） | |
| ユーザーの持ち込みネタ（案件B、ワイルドカードの直感枠、案件Aの固定題材）の選定 | 確認が必要（2026-12-09決定） | |
| 弱い週に驚き4未満の候補をあえて作る（試行期間中） | 確認が必要（2026-12-09決定） | |
| 編集長が決めかねる選定・問い | 確認が必要（2026-12-09決定） | |
| 上に書いた範囲外の指示 | 確認が必要 | |

**確認なしで実行する範囲:** 開発・仕様変更・調査・集計。YouTube コメントへの返信。#cc-reports への報告。
**確認なしにやらないもの（上の表）に、コメント返信は含めない**（2026-11-17決定。以前の `kl-new.md` との文書のずれは 2026-11-29 に解消）。

## 5. 要確認の一覧（この表を作った時点）

1. repos.json の現物との照合（本表の「無人実行」の表は 2026-11-29-003 の記録の転記）。
2. `.claude/commands`・`.claude/agents` が extra_paths に残っている場合に、deny_edit が実際に効くか。
3. 無人実行で拒否が実際に効くか（次の無人案件のログで確認）。
4. LW の `team/autonomy_boundary.md` との項目単位の突き合わせ（今回は読んでいない）。
5. `com.naru.kl-related-auto` の現状（登録の有無）。
6. 案件Aの統合経路の実アップロード試験と、kl-manager の3回目の判定。
