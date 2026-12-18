# 影の台帳（2026-12-18 開始、なるさんの決定）

ネタ集めの新方式（Muse が毎日・無人で集める収集層）を、本番を変えずに並行で試すための記録。
決定の経緯は `handoff/results/2026-12-18-001.md`、決定の連絡は #cc-inbox 2026-12-18 12:16（Muse の note）。

## 置き場所と書き方
- `data/shadow_ledger.jsonl`。1行1候補、追記のみ。同じ `id` の新しい行で更新する。初出から21日で失効扱い
- 本番の `news_candidates.json`・`news_pool.json`・`weekly_slate.json` には書かない（GitHub Actions の正本と競合させない）
- 順位・点は書かない。事実だけ。Muse の推し（`muse_pick`）は週5件まで

## 列
`id` / `first_seen` / `event_date` / `title` / `change_line`（何が変わったか1行） / `jp_when`（日本でいつ使えるか） /
`price_timing_condition` / `source_class`（yahoo・gnews・overseas・prtimes・other） / `source_url` /
`primary_url` と `primary_status`（未確認なら unverified） / `signal_type` / `signal_value` /
`signal_measured`（direct・search・none） / `signal_at` / `genre` / `series` / `muse_pick` /
`existing_match`（未収集／プールにあり未採点／予備採点・ゲートで除外（理由つき）／下書きに提示済み／月曜の収集より後。セッションが週1回埋める） /
`gate_dropped`（どの関門で落ちたか。2/15 の凍結解除の材料）

## 興味信号
- 2027-02-15 までは記録だけ。採点・ゲートには入れない（D-2612-11 の凍結）
- その後に入れるなら、実測の注目度（buzz）の補助として。驚き・視聴者との合い方には混ぜない
- X のバズは参考表示だけ。直接測れていない値（`signal_measured` が direct 以外）は比較に使わない

## 比較（事前登録）
- 期間: 2026-12-21 の週から3週間。判定は 2027-01-18 の月次評価
- 物差し: 本番と同じ。「本命になれる候補」（一次資料確認済み・先行事例で外れない・驚き4以上、または2つ目の入口の3条件）の数を週ごとに比べる
- 採用を提案する線: 影が本番より週平均 +2本以上、かつ3週のうち2週以上で上回る
- あわせて見るもの: 取りこぼしの原因の内訳（`existing_match` ごとの件数）、裏取りで落ちた割合、照合の所要（週30分まで）

## 本番に採るとき
- 影から本番の制作に採る候補は、持ち込みネタに準じてなるさんの確認を取る
- 一次資料・先行事例・採点とゲートは本番と同じものを通し、ゆるめない。`topics_queue.json` に `ledger_origin: true` の印を残し、試行の判定で分けて数える
- 例: kl070（Atlas×Hyundai 工場試験）は、Muse の試行スキャン（12/18）由来で、なるさんの選択（12/18 12:18）で制作した
