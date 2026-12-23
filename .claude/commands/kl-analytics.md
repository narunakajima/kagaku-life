# /kl-analytics — くらしを変える科学 YouTubeアナリティクス分析

蓄積されたYouTube Analyticsデータから相対的な強弱パターンを把握し、
制作ルール（`query_vocabulary.json`のカテゴリweight・`.claude/commands/kl-new.md`の
選定基準等）に反映するコマンド。samurai-chroniclesの`/sc-analytics`と同じ構成を
踏襲しているが、KLはSCよりチャンネル規模・データ量が小さく、`combined_a3`レポートの
`subscribed_status`列が常に`unknown`で使い物にならない等の違いがあるため、
そのまま移植せず、以下の各所で意図的に差分を入れている（理由は該当箇所に記載）。

月1回程度の低頻度想定（毎エピソードではない）。
**2026-10-27〜、担当者制の月次評価もこのコマンドで行う（毎月第3月曜に前月分。公開話数が少なくても、作業記録による評価のために毎月実行する）。**
STEP 4 の解釈はKLチーム 編集長 ケビン（`kl-manager`） が行い、あわせて各担当（`team/TEAM.md` の名簿）の貢献を評価してフィードバックを返す。`docs/paper_selection.md`の
「カテゴリ重み（weight）とアナリティクス連動」に定めるとおり、**公開エピソードが
最低12話に達するまではweightを全カテゴリ均等のまま固定する**運用のため、
12話未満のうちにこのコマンドを実行してもweight見直しの判断材料にはしない
（トレンド把握・異常検知の目的でなら実行しても構わない）。

---

## STEP 1 — データ最新化

```bash
/usr/bin/python3 kl_yt_download_reports.py
```

**このプロジェクトのgoogle-authライブラリは`/usr/bin/python3`（Python 3.9系、
`~/Library/Python/3.9/site-packages`）にのみインストールされている。** デフォルトの
`python3`（Homebrew、`/opt/homebrew/bin/python3`）では`ModuleNotFoundError: No module
named 'google'`になる。`kl_sns_up.py`・`kl_yt_download_reports.py`・
`kl_analytics_report.py`（Google API呼び出しはしないが一貫性のため）はいずれも
`/usr/bin/python3`で実行すること。

**保存先はGoogle Driveの同期フォルダ（`~/Library/CloudStorage/GoogleDrive-<アカウント>/マイドライブ/Kagaku-Life/analytics/raw/`、2026-10-04〜）。**
以前はリポジトリ内の`analytics/raw/`（`.gitignore`対象）に置いていたため、MacBookとiMacで
取得済みのCSVがばらばらになっていた。Driveに移したことで両端末から同じデータを読める。
Reporting APIは古いレポートを一定期間で消すため、取得済みの過去分を残す意味もある。
新しいレポートは毎日作られるので、分析前は必ず実行して最新化すること。

## STEP 2 — 基本集計

```bash
/usr/bin/python3 kl_analytics_report.py
```

出力される内容:
- **チャンネル全体の月次露出トレンド**（インプレッション・再生数、`--after`/`--before`の
  期間指定の影響を受けず常に全期間で表示。カテゴリ別の優劣を論じる前に、それが
  チャンネル全体の構造的な増減でないかを切り分けるため）
- 全動画（本編・Shorts）の一覧（再生数・視聴分・平均維持率・完了率・インプレッション・CTR）
- 視聴維持率トップ5・ワースト5
- **カテゴリ別ロールアップ（本編のみ、公開後14日間のage-adjusted集計）。**
  測定窓（14日）が完了していない直近公開分は自動的に除外される。該当カテゴリの
  該当話数`n`が`MIN_CATEGORY_N`（現在3）未満の場合は「n不足のため参考程度」の
  注記が付く
- トラフィックソース別視聴数（`traffic_source_type`。コードのまま表示される
  ものがある場合は
  [公式ドキュメント](https://developers.google.com/youtube/reporting/v1/reports/dimensions#traffic_source_type)
  でコードの意味を確認すること）

期間を絞る場合:
```bash
/usr/bin/python3 kl_analytics_report.py --after kl010 --before kl020
```

**SCの`/sc-analytics`との既知の差分（意図的に移植しなかった項目）:**
- **新規視聴者獲得比率（非登録者視聴%、`subscribed_status`ベース）は実装しない。**
  KLの`combined_a3`データを確認したところ、この列は全行が`unknown`で埋まっており
  分析に使えない状態だった（SCと違いこの次元がAPI側で有効になっていない可能性が
  高い。原因調査は別タスク）。無理に実装すると常に無意味な数値を出すことになるため
  見送った。
- **`--min-impressions`/`--min-views`のような足切り閾値は導入していない。** SCは
  1500imp/50viewsを既定にしているが、KLは公開話数・再生数の絶対値がSCよりずっと
  小さく（本稿執筆時点で最大インプレッションの動画でも数千件程度）、SCと同じ閾値を
  適用するとほぼ全動画が「測定不能」になり分析自体が成立しない。代わりにカテゴリ
  ロールアップの`MIN_CATEGORY_N`（該当話数）でのみ低信頼の注記を出す設計とした。
  STEP4のOpus解釈時は、個々の動画のimpressions/views実数を必ず併記して人間・Opus
  自身が判断する
- **タイトル型別・登場人物数別の集計はない。** KLのエピソードJSONにSCの
  `character_ref`・タイトル型に相当する構造化フィールドが無いため、KL固有の
  比較軸は現状カテゴリ（`category_label`）のみ

## STEP 3 — 追加分析（必要に応じて）

STEP2の出力だけで判断がつかない場合、以下を人手で深掘りする:

- **カテゴリ単位のシグナル**（同一カテゴリの複数話が揃って強い/弱いか）。
  `topics_queue.json`の`queue`配列でカテゴリごとにepisode_idを拾い、STEP2の
  per-episode表と突き合わせる
- **Drive `Kagaku-Life/analytics/raw/`の生CSVを直接読む。** `kl_analytics_report.py`の集計に
  疑問がある場合（外れ値1本に引っ張られていないか等）は生データで検算する

## STEP 3.5 — チーム評価の材料をそろえる（2026-10-27〜）

```bash
/usr/bin/python3 team_stats.py --since {前月1日} > {scratchpad}/team_stats.md     # 高評価・コメント数（Reporting の集計には無い）
python3 team_log.py summary --month {評価する月 YYYY-MM} > {scratchpad}/team_log.md
python3 kl_cost.py month {YYYY-MM} > {scratchpad}/cost.md
python3 kl_analytics_report.py --early > {scratchpad}/early.md
python3 kl_qa_gate.py show > {scratchpad}/qa_state.md
```

`team_stats.py` はコメント返信用のトークン（`yt_token_kl.json`）を使う。
請求額が分かる月は `python3 kl_cost.py reconcile {YYYY-MM} --billed {USD}` で突き合わせる。

**Studio の画面で見る項目（月1回、2026-12〜）:** 評価する月に公開した本編のうち、インプレッションの多い3本について、YouTube Studio の
「アナリティクス → エンゲージメント」の維持率のグラフから、30秒時点・1分時点の残存率と、大きく落ちる位置（秒）を控える。
チャンネルの「視聴者」タブから、年齢・性別（出なければ「データ不足」と書く）を控える。サムネイルの「テストと比較」を登録した回があれば、その結果（勝った案・割合）も控える。
制作専用 Chrome で開き、操作の前に URL のチャンネルIDを確かめる（CLAUDE.md「Chrome 作業の前の接続先の確認」）。見るだけで、設定は変えない。
控えた数字は `{scratchpad}/studio.md` に書き、STEP 4 の編集長への依頼文に入れる。

## STEP 3.6 — 掲示板の読み合わせ（2026-12-23追加。初回は 2027-01-18 の月次評価）

評価する月の `team/bulletin/{YYYY-MM}.md` を、編集長が取りまとめる前に担当者が読み合わせる。書き込みが0件なら、その旨を STEP 4 の依頼文に書いて飛ばす。

1. `python3 kl_bulletin.py check --month {YYYY-MM}` で転記漏れと件数を確かめ、「書き込み」をこの時点の原案として確定する（以後その月分に書き込みを足さない）
2. **ほかの担当を呼ぶ前に、進行担当が自分の反応を先に書く**（他人の反応を見て書かないため）
3. ミア・ライアン・グレース・レオ・クロエを1人1回ずつ、`kl_prompts/bulletin_review_prompt.md` の依頼文で呼ぶ（`model` は担当の定義どおり。並行でよい）。
   渡すのは、書き込みの全文、最新の評価の該当節、閉じた改善アクションの一覧。**ほかの担当の反応は見せない。エマは呼ばない**（初見の立場を保つため）
4. 返ってきた意見を、`## 読み合わせ` 節に担当ごとのブロック（`### {担当名} {YYYY-MM-DD}`）で原文のまま追記する
5. 呼び出し回数と、分かればトークンの実測を控え、STEP 4 の依頼文に入れる

## STEP 4 — 解釈・提言とチーム評価を編集長に委任（2026-10-27〜 編集長）

**理由:** STEP1-3（集計の実行自体）はスクリプトでモデル非依存。Opusが効くのは
「その結果をどう解釈し、次のアクションにどうつなげるか」の部分のみ。本コマンドは
月1回程度の低頻度なのでOpus利用によるコスト増もほぼ無視できる。

STEP1-3で得た**集計結果**（生CSVではなく集計済みの数値・比較表）を`Agent`ツールで
編集長（`subagent_type: "kl-manager"`、`model: "opus"`）に渡す。編集長は会話履歴を持たないため、
以下を明示的に含めること:

- STEP2-3で得た集計結果（数値・比較表）全文
- 過去の分析結果・意思決定の記録（project memoryのYouTubeアナリティクス関連メモの要約）
- 現在の`topics_queue.json`の`queue`配列のうち直近数話分の構成
  （**配列の並び順どおり**のcategory構成。同一カテゴリの連続がないか等、
  順序自体も判断材料にするため）
- **チーム評価の材料（STEP 3.5）:** `team_stats.md`・`team_log.md` のパスと、評価する月
- **共有コンテキスト（`team/shared_context.md`）:** 有効な決定・事情と係属中の論点。月次評価では、失効分の整理と、報告への「Muse向けの学び（3〜5行）」の節の追加も編集長が行う

**KLは`topics_queue.json`に`hypotheses`セクションを持たない**（SCとの構造的な
差分）。仮説の検証・ステータス更新はこのコマンドの対象外とする。仮説レジストリを
KLにも導入するかどうかは別途検討する。

Agentプロンプト:
```
以下はくらしを変える科学（kagaku-life）のYouTubeアナリティクス集計結果です。

{集計結果}

過去の分析結果・意思決定の記録:
{project memoryの要約}

現在のトピックキュー（直近数話分の**配列並び順どおり**のcategory構成）:
{サマリ}

以下を行ってください（日本語で）：
1. 各指標について、サンプルサイズ・外れ値の影響を踏まえて統計的に妥当な解釈かを
   検証する（小さいnでの早合点、外れ値1本への依存がないか。必要ならこの集計結果
   だけでなく`~/Library/CloudStorage/GoogleDrive-<アカウント>/マイドライブ/Kagaku-Life/analytics/raw/`の生CSVを直接読んで検算してよい）
2. 複数指標を横断した傾向を統合的に解釈する
3. 具体的なアクション提言（優先度つき）— `query_vocabulary.json`のカテゴリweight・
   `.claude/commands/kl-new.md`の選定基準・BGMトーン等、制作ルールに反映すべき変更
4. まだ判断を保留すべき（データ不足の）項目があれば明記する
5. キューの投入順序自体（同一カテゴリ・弱いトピックの連続がないか）に問題があれば
   指摘する

**以下は必ず守ること（過去にsamurai-chroniclesの監査で発覚した誤りの再発防止）:**
- 公開後14日の期間集計で、**測定窓（14日）が完了していない動画をコホート比較に
  含めない**（`kl_analytics_report.py`のage-adjusted集計は既に窓未完了を除外
  済みだが、生CSVを直接集計し直す場合は自分で同様の除外を行うこと）
- コホート間比較を行う場合、**各動画のクリック数・インプレッション数を併記**する
  （KLはSCの`--min-impressions`のような足切りをしていないため、実数が小さい
  比較を「有意」と呼ばないこと）
- コホートの境界（例:「9月公開分」）は**公開月で固定**し、都合の良い結果が出る
  ように事後的に境界を動かさない
- 複数のカテゴリ・期間を横断的に走査して「最良の結果」を報告する場合は、
  **走査した候補数と多重比較の影響**を明記する

続けて、{YYYY-MM} のチーム評価を行ってください（手順と書き出す物は、あなたの定義の「仕事 1: 月次評価」と team/TEAM.md）:
- 高評価・コメント数: {team_stats.md のパス}
- 作業記録の集計: {team_log.md のパス}
- 掲示板: team/bulletin/{YYYY-MM}.md（書き込みと読み合わせ。読み合わせの呼び出し回数・トークン: {実測}）。
  取りまとめ（採用／保留と失効日／見送りと理由）をこのファイルの「取りまとめ」節に書き、評価ファイルの「掲示板」節に運用の記録を書いてください
報告は「アナリティクスの提言」「チーム評価の要約」「ユーザーの承認が要る提案」に分けてください。
```

`run_in_background: false`で結果を待つ。

## STEP 5 — ユーザーへ提示・承認

編集長の提言とチーム評価の要約（担当ごとの総合評価と一言、改善アクションの判定結果と新しく出したアクション）をユーザーに提示し、`query_vocabulary.json`のweight・
`.claude/commands/kl-new.md`等への反映可否を確認する。ここで自動確定はしない。
ノート（`team/notebooks/`）と評価の記録（`team/evaluations/`・`team/scorecards.jsonl`）は編集長がすでに書いているので、
ユーザーが内容に異論を出した場合だけ直す。

## STEP 6 — 承認内容の反映

承認が得られた項目について:
- `query_vocabulary.json`の該当カテゴリの`weight`を更新
- 必要なら`.claude/commands/kl-new.md`の該当ルールを更新
- 分析結果と意思決定の経緯をproject memoryに記録（数値・根拠・Why・How to applyを含める）
- 担当の定義（`.claude/agents/`）・名簿の変更が承認されたら反映し、`team/TEAM.md` の名簿の表もそろえる
- `team/` の変更（評価・ノート・作業記録）をコミット・プッシュする
