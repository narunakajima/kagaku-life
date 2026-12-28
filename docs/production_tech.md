# 制作の技術メモ（動画構成・画像・QA・カメラ・テロップ・JSON形式）

> この文書は 2026-10-24 に CLAUDE.md から移した詳細・記録。本文は移す前のまま（見出しの名前も同じ。コードや手順書の「CLAUDE.md「〇〇」参照」は、ここの同名の節を指す）。

## コンテンツ設計（エピソードJSON）

エピソードの正データは Samurai Chronicles と同様、構造化されたJSON
（`episodes/kl{NNN}.json`、今後作成）とする。LWのようなフリーフォーム
テキスト台本ではなく、`kl_video_gen.py` 等のスクリプトが直接読める構造化データを
正とする方式（2026-08確定）。

### 動画尺・シーン数（2026-08確定）

企画書の「静止画10枚程度」は初期の企画メモの数字で、動画尺・ナレーション分量からの
逆算ではなかった。実際に必要な構成要素から逆算し、以下に確定する。

- **動画尺（2026-10-18改訂、なるさんの指示）: 最優先は「ちゃんと伝わる・分かりやすい」こと。尺はそれに合わせて最適化した結果で、
  6分・7分・9分といった尺・字数・シーン数の制約に引っ張られない。** 説明が必要なら必要なだけ足し、冗長なら削る（短くなる回があってもよい）。
  尺は、台本を書いたあと・音声を作ったあとに測って報告するだけで、削る・足す理由にしない（YouTube の仕様上の制約、概要欄5,000字などは別）。
  旧方針の記録: 2026-08-20に目標を7〜9分（当初6〜8分から、総視聴時間で不利にならないよう引き上げ）、2026-08-27に許容下限を6分としていた
  （kl006で、文字数ベースの見積もりより実際のTTSが速く完成尺が長くなることが判明）。kl046で、説明が足りない（主語の省略、用語の
  未定義、たとえの不備）という指摘が10回近く続き、尺の目安が説明を削る・詰め込む方向に働いていたため、この方針に改めた。
- **シーン数: 10〜15シーンの可変レンジ**（2026-10-18: 上の動画尺の方針により、伝わるために必要なら超えてよい目安にすぎない。固定10枚ではない。2026-08-20改訂、
  当初10〜13としたが、複数論文回で「生活への影響」を複数の具体的な情景に
  分けてビジュアル化する場合は15シーン程度まで許容する）。SCと同じく、
  クリップ尺は実際のナレーション音声の長さから決定する方式とし、
  シーン枚数を先に固定しない
- 内訳の目安: フック1 / 出典明示1 / 論文の背景・課題設定1〜2 / 論文の内容・手法・結果
  2〜3 / グラフ・比較図1〜2（企画書の画配分方針を踏襲） / 生活への影響2〜5 / 締め1
  （複数論文回は「論文の内容・手法・結果」を論文数に応じて増やす。「生活への影響」も
  1つの抽象的なまとめ文で終わらせず、朝・夕方・休日のような複数の具体的な瞬間に
  分けて描くとビジュアル的な説得力が増す）

### 動画全体構成（2026-08-21確定）

SCの `sc_video_gen.py` と同じ構成にする: **[ティザー] → [ロゴイントロ] →
[本編シーン] → [ロゴアウトロ]**。

**2026-09-29改訂: ロゴイントロ（4秒）は廃止し、[ティザー] → [本編シーン] →
[ロゴアウトロ] にした。** YouTube公式ブログの助言（長尺動画は冒頭5〜10秒で約束した
話題に入る、冒頭にもたつくロゴを置かない）と、本編の平均視聴が17〜73秒で冒頭に
離脱が集中していた実データに基づく（`PIPELINE_REDESIGN.md` §9）。あわせて
ティザーの1カット目で視聴者側の問い（`entry_question`）を言う形にした
（`/kl-new` STEP2「teaser」）。以下の記述のうちロゴイントロに関する部分は旧構成の記録。

- **ロゴイントロ/アウトロは別動画ファイルを用意する必要はない。** SCの
  `make_intro_clip`/`make_outro_clip` は、静止画ロゴPNG（`LOGO_PATH`）を
  暗い背景色の上にoverlayし、チャンネル名・CTA文言をdrawtextで重ね、
  フェードイン/アウトを付けた数秒のクリップをffmpegでその場で生成する
  方式で、あらかじめ動画ファイル（LOGO.mp4等）を作っておく必要がない。
  kagaku-lifeも同じ方式で、既存の静止画ロゴ（Google Drive
  `Kagaku-Life/LOGO.PNG`）から `kl_video_gen.py` 実装時に同様のイントロ/
  アウトロクリップを生成する想定。
- **ティザーは本編`scenes`配列に統合済み**（`teaser`シーンタイプ、上記
  「ティザー」参照）で、SCのように独立した特別枠（S00等）にはしていない。
  そのため `kl_video_gen.py` は `scenes` を `teaser` タイプとそれ以外の
  2グループに分け、それぞれ内部でクロスフェード結合してから
  `[teaser_video, intro_logo, main_video, outro_logo]` をハードカットで
  連結する。
- アウトロのCTA文言は「kagaku-life.com／毎週更新・チャンネル登録
  お願いします」で確定（2026-08-22、公式ドメイン`kagaku-life.com`取得に
  伴いSCと同じ構成——1行目=公式サイトURL、2行目=更新頻度+登録CTA——に
  変更。ロゴバッジ自体にチャンネル名が書き込まれているため、1行目で
  チャンネル名を繰り返すより新規情報のドメインを載せる方が有用）。

**`kl_video_gen.py` 実装済み（2026-08-21）。** SCの `sc_video_gen.py`
（Ken Burns・クロスフェード・BGM3曲ミックス・テロップ焼き込み）と同じ
仕組みを移植し、kl001で実際に動画を生成して確認した。

- 出力解像度は `kl_image_gen.py` が実際に生成する画像のネイティブ解像度
  （1408×768、gemini-3.1-flash-imageのデフォルト横長比率）をそのまま使う。
  2026-10-07に画像モデルを `gemini-nano-banana-2.1` へ移行（旧モデルは2026-10-29提供終了）。
  新モデルの横長は実測1376×768で幅が32px狭いため、`kl_video_gen.py`の
  Ken Burnsは引き伸ばさず「拡大して覆う→中央で切り抜く」方式に変更した
  （上下が約9pxずつ切れる。出力は従来どおり1408×768）。
  無駄なアップスケールを避けるため。
- BGM3曲の境界計算は、CLAUDE.md「境界計算ルール」（境界1=最初の
  `context`/`finding`シーン開始、境界2=最初の`impact`シーン開始）を
  本編（ティザーを除く`scenes`）に対して適用し、`teaser_block_dur +
  INTRO_DURATION`（ティザー+ロゴイントロの尺）を加算してグローバル時刻にする。
- テロップは各シーンの `telop_cards`（シーン内相対時刻）に、そのシーンの
  グローバルオフセット（クロスフェードを考慮したシーン開始時刻）を加算し、
  完成後の動画全体に対してdrawtextで焼き込む（kl_telop_gen.pyのburn_telopと
  同じ仕組みをグローバル時刻版に拡張）。
- **動作確認（kl001）:** 18シーン（ティザー4+本編14）から一発で成功、
  合計尺7.7分（目標7〜9分の範囲内）。t=2s（ティザー+テロップ）・t=16s
  （ロゴイントロ）・t=25s（本編冒頭+テロップ）・t=456s（ロゴアウトロ+CTA）の
  4箇所をフレーム抽出して目視確認し、いずれも意図通りだった。

### シーンタイプ体系とBGM3曲構成の対応（2026-08確定、旧形式。掛け合い形式は `kl_dialogue.SCENE_TYPES` と各シーンの `bgm_role`）

上記の内訳をそのまま `scene.type` の値にする。`kl_video_gen.py`（今後作成）は
SCの `sc_video_gen.py` と同じ考え方で、シーンタイプの並びからBGM3曲
（序盤intro／中盤main／終盤outro）の切り替え境界を自動計算する。

| type | 内容 | BGM役割 | 画風 | ナレーター |
|---|---|---|---|---|
| `teaser` | 冒頭の離脱回避ティザー（本編の`impact`シーンの一部を数秒先出し） | intro | 物語調イラスト | 生活者ボイス |
| `hook` | 主人公の自己紹介（3〜5秒） | intro | 物語調イラスト | 生活者ボイス |
| `citation` | 出典明示（5〜10秒、大学名・発表年等） | intro | 物語調イラスト | 研究ボイス |
| `context` | 主人公が抱える課題の説明 | main | 物語調イラスト | 生活者ボイス |
| `finding` | 課題を解決しうる研究の紹介（内容・手法・結果） | main | 物語調イラスト | 研究ボイス |
| `data` | グラフ・比較図・フローチャート | main | チャート調（BASE_CONTEXTと別トーン） | 研究ボイス |
| `impact` | それが実現した未来の暮らし（主人公視点） | outro | 物語調イラスト | 生活者ボイス |
| `closing` | 締め | outro | 物語調イラスト | 研究ボイス |

**境界計算ルール**（SCの `rising_action`/`climax` 境界判定と同じ考え方）:
- 境界1（intro→main）: 最初の `context` または `finding` シーンの開始位置
- 境界2（main→outro）: 最初の `impact` シーンの開始位置

`data` タイプのシーンは、企画書の画配分方針（1〜2枚のグラフ・比較図）に対応する。
`kl_image_gen.py`（今後作成）は `data` タイプの場合、物語調イラストのBASE_CONTEXTではなく
チャート・フローチャート向けの別プロンプトテンプレートを使う。


### 実物の写真（2026-11-04〜、`kl_photo_commons.py`）

実在の製品・機体の見た目が話の中心の回は、イメージ図より、ライセンスが明記された実物の写真を優先する。写真は
Wikimedia Commons のパブリックドメイン・CC0・CC BY・CC BY-SA のものだけ。`kl_photo_commons.py` が、検索・取り込み
（1920x1080、右上に出所のクレジット入り（2026-11-08〜。右下は字幕帯と立ち絵に隠れるため）。縦長でも中央に置き、両側はぼかした背景）・出所の記録（`assets/photos/kl{NNN}_S{NN}.json`）・
概要欄の「【写真クレジット】」・整合の確認（`audit`、`kl_dialogue.py check`）を行う。シーンは `image_asset: "photos/kl{NNN}_S{NN}"`・
`real_photo: true`（AIの画像生成・画風チェックの対象外、「イメージ図」の注記も不要）。公式サイト・報道・SNSの写真は許諾なく使わない
（1X の報道用素材は「報道機関向け・商用不可・それ以外は書面の許諾が必要」。手順は `.claude/commands/kl-new.md` STEP2 の「実在の製品・機体」）。

### 画像スタイル（2026-08-21改訂）

`gemini-3.1-flash-image` で実際に複数テイストを比較検証し、以下2種のBASE_CONTEXTに
確定した。`kl_image_gen.py`（今後作成）はシーンの `type` に応じて使い分ける。

**物語シーン用（`hook`/`citation`/`context`/`finding`/`impact`/`closing`）:**
```
Rich flat editorial illustration style with soft warm lamp/window lighting and a
subtle grain/noise texture overlay: naturalistic character proportions and skin
tones, gentle shading gradients rather than flat cel-shading. Muted, sophisticated
palette (slate blue, teal, warm gray) with one warm coral/amber accent light
glowing softly within the scene. Cozy, intimate, magazine-editorial illustration
quality. Not photorealistic, no anime style, no harsh dramatic light rays.
Characters have authentically Japanese facial features (this is a
Japanese-audience channel) — not Western or ambiguous.
```
**改訂の経緯:** 当初は「シネマティックな光（強い指向性の光・深い陰影）」を採用した
が、実際にkl001本編のシーンで運用してみると演出が強すぎてクセがあると判断し、
より落ち着いた「暖色グレイン」路線（柔らかいランプ光・粒子感のあるテクスチャ・
控えめな陰影）に差し替えた。あわせて、以前のテストで日本人ではなく欧米人の
顔立ちで生成される問題が見つかったため、キャラクターの容姿を明示的に指定する
一文を追加した。ミニマル路線・紙工作風・ソフト3D路線・完全にフラットで陰影の
ない「無印リッチフラット」は比較の結果不採用（無印はクセがない一方、単調で
安っぽく見えたため）。

**`data` タイプ専用（物語シーンとは別トーン）:**
```
Simple, clean, minimalist flat infographic bar chart — like a basic data
visualization slide, NOT an artistic or abstract illustration. Plain solid flat
colors only, no dramatic lighting, no light rays, no gradients, no texture, no
decorative background shapes. Cool color palette (deep blue, teal) for baseline
values, one warm coral/orange color for the improved/highlighted value.
If the scene description specifies Japanese text labels (e.g. a short title or
group names), render them directly in the image in a clean, legible sans-serif
font as accurately-spelled Japanese text — do not omit them. Do NOT invent or
add any text, numbers, or labels beyond exactly what the scene description
specifies; if no specific number/percentage is given, do not fabricate one.
```
**「テキストなし」方針は2026-08-26に撤回した（kl005で発覚）。** 当初
「ABSOLUTELY NO TEXT」としていたのは、AI画像生成が日本語テキストを
正確に描画できなかったため（下記2026-08-21の記述参照）。しかし
`gemini-3.1-flash-image`の日本語テキスト描画精度が実用レベルまで
向上したことを実際にテスト生成で確認した（ユーザー指摘、kl005で
「グラフですが、やはり文字が入らないと何のことかわからない」との
フィードバックを受けて検証）。数字（棒グラフの実測値等）は捏造せず、
**論文本文に実際に記載されている数値のみ**を使うこと（PLOS ONE等の
オープンアクセス論文であれば、掲載された表・図の実測値をそのまま
チャートに反映してよい。ただし学術的な表形式をそのまま転載するのではなく、
チャンネルの視認性重視のフラットインフォグラフィックスタイルで独自に
描き直す——生の学術表は統計記法が多く読みにくいため）。`kl_image_gen.py`の
画像QA（Gemini Vision）も、`data`タイプ・`style: "chart"`のシーンでは
「テキストの存在自体」ではなく「ガーブレ・誤字・シーン記述にない数値の
捏造」のみをTEXT issueとして扱うよう変更済み（`allow_text`引数）。
**小さい変化量（例: -0.2 vs -0.7）をそのままバーの高さにすると、絶対値では
小さな差でも比率が誇張されて見える問題が実際に発生した**（kl005の
Shorts用抑うつスコアチャート）。この場合は変化量ではなく、測定前後の
実数値（例: 6.5→6.4 と 5.9→5.2）をペアの棒グラフとして見せる方が、
誇張なく実態に近い印象になる。

**介入群・対照群を比較するグラフで、時間軸のラベルに「介入前」「介入後」を
使わない（2026-08-26追加、kl005で発覚）。** RCT論文の記法としては
「介入前後」は研究期間全体を指す一般的な表現だが、チャートの各バーに
機械的に付けると「対照群（交流なし）にも“介入”があったのか？」という
誤解をユーザーから実際に指摘された。介入群・対照群どちらのバーにも共通して
使える中立的な時間表現（例: 「はじめ」「数週間後」）を使うこと——
「介入」という語は、それを受けた群だけに結びつく言葉であり、比較対象の
両群にまたがるラベルとしては不適切。
**なぜ物語シーンと同じ演出的なスタイルを流用しないか:** 検証時、物語シーン用の
リッチフラット・シネマティックライトのどちらのスタイルでも、比較棒グラフが
「アート作品」寄りになりすぎて、パッと見て数値の大小が伝わりにくくなる問題が
確認された（雰囲気重視のスタイルとデータの視認性はトレードオフになりやすい）。
`data` タイプは意図的に演出を抑え、視認性を最優先したチャート専用スタイルとする。

**「no legible text」だけでは不十分、明示的な禁止文が必要（2026-08-21追加）:**
kl001の実生成テストで、「no legible text or numerals」という控えめな表現では
AI画像生成が英語のラベル文字（年号・タスク名等）をはっきり描画してしまう
問題が確認された。「ABSOLUTELY NO TEXT」のように強く明示し、「キャプションを
入れたくなってもその余白は空白のままにする」旨まで書くことで解消した。

**CHART_CONTEXTが「bar chart」と決め打ちしていると、シーン固有の構図が
上書きされる（2026-08-21追加）:** 「同じ壁に複数チームが別角度から挑む」
という`data`シーン（壁＋矢印＋トレンド線の構図をimage_promptで指定）が、
何度再生成しても単純な棒グラフに戻ってしまう問題が発生した。原因は
CHART_CONTEXT側が冒頭で「flat infographic **bar chart**」と明言していた
ため、シーン固有の指示より強く効いてしまっていたこと。CHART_CONTEXTを
「diagram or chart」という汎用的な表現に変更し、「シーンの記述に具体的な
図の種類が書かれていればそれに従う（bar chartとは限らない）」と明記して
解消した。`data`タイプのシーンで棒グラフ以外の構図（矢印・収束点等）を
使う場合は、この汎用化されたCHART_CONTEXTが前提になる。

**`finding` シーン内の「コーナー要素」も視認性を優先する（2026-08-21追加）:**
`finding` タイプのシーンでナレーションの数値を反映する棒グラフ・比較リング等の
コーナー要素（上記「finding シーンで成果の数値に触れる場合の画像表現」参照）は、
シーン全体はBASE_CONTEXTの演出的なスタイルで描きつつ、要素自体は
`data` タイプに近いシンプルなフラット表現に留める旨をimage_promptに明記する
（例: "a small flat corner graphic — no larger than roughly one-eighth of the
frame, tucked unobtrusively in a corner, kept plain and contrasting with the
richer main illustration for legibility, absolutely no text or numerals"）。
kl001の初回テストでは「small」とだけ書いたコーナー要素が画面の1/4近くを
占める大きな白いポスターのように浮いてしまったため、「1/8以下」という
具体的なサイズの目安を明示するよう改訂した。演出と視認性のトレードオフは
`data` タイプ単体だけでなく、`finding` シーンの装飾要素にも同様に起こりうる
ため。

**時間帯の指定は明示する（2026-08-21追加）:** 「morning」「早朝」等の時間帯を
言葉で示すだけでは、AI画像生成が誤って夜空（月・星）を描くことがあると
kl001の検証で判明した。`image_prompt`では時間帯を視覚的に明示する
（例: "soft morning daylight coming through the window (not night — clearly
bright dawn light)"、"evening — warm interior lighting with a dusk sky visible
through the window"）。

### 画像QA（2026-08-21追加）

samurai-chroniclesの `sc_image_gen.py` の画像QA（Gemini Vision）と同じ考え方で、
`kl_image_gen.py` に自動QAを組み込んだ。それまでの不具合（ロボットの顔が人間的、
複数人物が同一人物に見える、文字混入等）はすべて人間の目視確認頼みだったため。

**流れ:** 生成 → `gemini-3.6-flash` の画像理解でQAチェック → NGならQAの指摘内容を
プロンプトに追記して自動再生成（最大2回試行。SCの実績データで3回目以降は
効果が薄いことが判明していたため2回に設定）。それでも解決しなければ、その旨を
表示してユーザーの目視確認に委ねる。

**QAカテゴリ（SCの時代考証・髪型カテゴリの代わりに、kagaku-lifeで実際に
繰り返し起きた問題をカテゴリ化）:**
- `MISMATCH` — シーン内容と食い違う
- `DISTORTION` — 手・顔・身体の歪み
- `TEXT` — 読める文字・数字・透かしが写り込む
- `STYLE` — 意図した画風（物語調イラスト／チャート）と異なる
- `FACE` — 研究用ロボットの頭部が機械的であるべきなのに人間的な顔になっている
- `DUPLICATE_PERSON` — 別人であるべき複数人物が同一人物に見える

**動作確認（2026-08-21、kl001のS9で実施）:** 実際にQAが「研究者がアメリカ人
という指定に反して東アジア系に見え、タブレットも持っていない」という
MISMATCHを検出し、2回目の自動再生成で解消することを確認した。

`--no-qa` オプションで従来通りQAなしの生成もできる（QA自体もGemini APIの
追加コストがかかるため、大量の一括再生成で確認目的だけの場合など）。
QA結果は `~/Desktop/kagaku-life/image_qa_result.json` に保存する。

**シーン間の画風ドリフト検出（2026-09-01追加）。** 上記の単体QAの`STYLE`
カテゴリは「このシーンが文章で書かれたハウススタイル（BASE_CONTEXT等）に
合っているか」しか見ておらず、各シーンが個別には「物語調イラストらしい」
条件を満たしていても、同じエピソードの他シーンと比べてテイスト（グレインの
強さ・線の太さ・陰影のつけ方・彩度）がズレているケースを検出できない問題が
実際に発生した（1枚ずつ独立にQAしているため、比較対象がそもそも存在しない）。
対処として、物語調イラストのシーン画像（`data`タイプは意図的にトーンが
異なるため対象外）を全枚数まとめてGemini Visionに渡し、「テキスト上の
スタイル定義との一致」ではなく「画像同士の相対的な一貫性」を判定させる
専用チェック（`check_style_drift()`）を`kl_image_gen.py`に追加した。
外れ値と判定されたシーンは、他の（外れ値でない）シーンの1枚を参照画像
として渡しつつ、指摘内容をプロンプトに追記して1回だけ自動再生成する。
比較対象が2枚以下の場合は誤検知しやすいため判定自体をスキップする
（`MIN_IMAGES_FOR_STYLE_DRIFT_CHECK = 3`）。このチェックは`--scenes`で
一部シーンだけ再生成した場合も、出力フォルダに存在する全物語シーン画像を
対象に毎回実行される（一部再生成が過去に承認済みの他シーンと乖離する
ケースを検出するため）。`--no-qa`指定時はスキップされる。

### 台本ファクトチェック（`kl_fact_check.py`、2026-08-21追加）

STAGE3（`kl_paper_hypecheck.py`）は**論文選定段階**で「論文本体 vs 二次報道」を
検証するが、**台本執筆後**に「実際に書いたナレーション vs 論文本体」が
食い違っていないかは、これまで`kl_confirmation_doc.py`のチェックリスト
（項目を列挙するだけ）を見て人間が目視で照合する運用だった。両者は同じ
「Gemini＋検索グラウンディング」という手段を使うが、チェック対象・
タイミングが異なる別工程であることに注意（STAGE3=論文選定前、本項目=
台本執筆後）。

`kl_fact_check.py` は `episodes/kl{NNN}.json` の `reference_index` 付き
シーン（finding/data）を参照論文ごとにまとめ、Geminiに実際に論文を検索・
確認させたうえで次を照合する:
- 数値（成功率・人数等）が論文本文の記載と一致しているか
- 所属機関名が出典の記載と一致しているか
- ヘッジ表現（研究段階である旨）が省略されていないか
- 論文が扱っていないスコープにまで話を広げていないか（誇張の混入）

「査読」「プレプリント」語の混入チェックは検索不要の単純な文字列判定のため、
Gemini呼び出しとは別にPythonで直接行う。Opusは使わない（STAGE2/3と同方針）。

**動作確認（2026-08-21、kl001で実施）:** 4本の参照論文すべてで`ok`判定。
Geminiが実際に論文の表・具体的な数値（例: DeMaVLAのTable 5の
Pre-training Scaling Analysis）まで引用して照合しており、単なる
形式チェックではなく実質的な検証になっていることを確認した。

### zoom_anchor（`kl_zoom_anchor.py`、2026-08-21追加）

`kl_video_gen.py`（今後実装）のKen Burnsエフェクトで、ズームの焦点が
画像の中心（0.5, 0.5）固定だと主被写体からズレることがあるため、SCの
`sc_zoom_anchor.py` と同じ考え方で、生成済み画像の主被写体重心を
Gemini Visionで判定し `scene.zoom_anchor` に書き込む先出し処理を用意した
（動画生成本体より先に、画像QAと同じタイミングで実行できる独立した工程）。

**SCとの違い:** SCは `character_ref`（固定キャラクター）を前提に「顔〜胸」を
対象とし、2人構図は対象外にしてpan処理に譲る。kagaku-lifeには
`character_ref`の概念がなく、主人公はエピソードごとに変わり、ロボットや
チャート図解が主役になるシーンもあるため、判定対象を**「画像内で視線が
集まる主被写体（人物・ロボット・図解の中心要素等）」という汎用的な表現に
一般化**し、対象シーンも `character_ref` の有無ではなく **`ken_burns` が
`zoom_in`/`zoom_out` のシーン全般**（pan/staticは対象外）に変更した。

**出力形式:** `scene.zoom_anchor = {"x": 0.0〜1.0, "y": 0.0〜1.0}`
（左上が0,0・右下が1,1の正規化座標）。

**動作確認（2026-08-21、kl001で実施）:** `ken_burns`が`zoom_in`/`zoom_out`の
全10シーンで判定・書き込みに成功した。

**カメラワークをSCと完全に同じ仕様にした（2026-08-25、最終確定）。**
kl004制作中にユーザーから「SCではズームイン/アウト・2人構図・3人以上の
構図で細かくカメラワークが制御されている、ここでも同じ制御をしたい」と
指摘があり、`kl_zoom_anchor.py`のGemini Vision判定を拡張して構図タイプ
（1人/2人/その他）を判定するようにした。当初は`ken_burns`が
`zoom_in`/`zoom_out`のシーンのみを対象に、`static`はより控えめなズーム
（後述）に留める案だったが、調査の過程でSCの`infer_zoom_anchor()`は
**全シーンに対して必ず何らかのeffectを返す**（`character_ref`の有無・
構図タイプだけで機械的に決まり、JSON側の`ken_burns`値は実質参照されない）
ことが判明した。つまりSCでは`static`/`pan_left`/`pan_right`が選ばれることは
そもそも無い。ユーザーの「SCと同じ仕様にしてください」という指示を受け、
kagaku-lifeも**全シーンを対象に**`kl_zoom_anchor.py`が`scene.ken_burns`を
判定結果で上書きする方式に統一した:
- **1人構図（人物・ロボット等の単一主被写体）→ `zoom_in`**（`zoom_anchor`
  が焦点座標）。
- **2人構図（画面の左右に分かれて向き合う/並ぶ等）→ `pan_zoom_out`**
  （片側→反対側へパンしてからズームアウトして全体を見せる。左右どちら
  向きにパンするかは`kl_video_gen.py`側でランダムに決める、SCの
  `pan_zoom_out_lr`/`pan_zoom_out_rl`と同じ仕組み）。
- **0人・3人以上（チャート図解等）→ `zoom_out`**（焦点は常に中央固定、
  SCと同じ）。

**構図判定は最初からGemini Visionに画像そのものを見せる方式（2026-08-26、
SC側のバグ修正を受けて確認）。** SCの`infer_zoom_anchor()`は当初
`character_ref`の有無と`image_prompt`のテキスト（"on the left"/"on the
right"が両方揃っているか）から機械的に構図タイプを判定していたが、
「対談」「対面」のように左右の文言を使わずに二人構図を描写したシーンを
1人構図と誤判定するバグがSC側で発覚し、画像をGemini Visionに直接見せて
判定する方式に修正された。kagaku-lifeは`character_ref`の概念がなく
主人公も毎回変わるため、`kl_zoom_anchor.py`は実装当初（2026-08-25）から
テキスト一致ではなく画像そのものをGemini Visionに渡す方式を採用しており、
このバグは該当しない（kl005で確認済み）。プロンプトにも「ignore tiny,
blurred, or background/crowd figures」を明示し、「主役1人＋背景の群衆」と
「対等な二人」の混同を防いでいる。**今後もこの画像ベース判定の設計を
維持し、テキストパターン一致に後退させないこと。**

**結果として`pan_left`/`pan_right`は実質使われなくなった。**
STEP2でのシーンJSON生成時に`ken_burns`へこれらの値を書いても、
STEP7（`kl_zoom_anchor.py`）で必ず上記3種のいずれかに上書きされる
（SCと同じ「JSON側の指定は事実上の初期値に過ぎない」仕様）。
`kl_video_gen.py`の`make_ken_burns`自体には`pan_left`/`pan_right`の
実装コードは残してある（無害・将来必要になった場合のため）。

**【2026-11-07 更新】掛け合い形式（kl031〜）の `check` シーン（資料カード `source_card`・グラフ `chart`）は、`kl_motion.py` が動かす。**
ズーム・パンはしない（数値の位置が動くと読み取りにくい、という2026-08-25の理由は今も有効）。代わりに、位置を動かさずに
「現れ方」だけで動かす: 紙が16px上がって落ち着く、背景のカフェがゆっくり流れる、引用の黄色いマーカーが引かれる、箇条書きが1行ずつ
現れる、`chart` は棒が伸びて数字がカウントアップする（`bar`／`number`）。文字・数字は実フォントで描く（AI生成なし）。
最後のフレームは静止画（`assets/cards/*.png`）と同じ。`kl_video_gen.py --no-motion`（または `KL_NO_MOTION=1`）で従来の静止に戻せる。
1シーンだけ確認: `python3 kl_motion.py preview --episode kl053 --scene 7 --out /tmp/x.mp4`。**以下は旧形式（`type: data`）の記述。**

**グラフの種類と注釈（2026-11-07、handoff 2026-11-07-003）**: `chart.kind` は `bar`（棒が伸びる）／`line`（折れ線が左から右へ伸び、点の値が順に出る。items 2〜8点、`min` で下限を指定可）／`number`（数字のカウントアップ）。
`chart.annotations: [{"target": items の番号かラベル, "text": 12字以内（省略可）, "at": 出す秒（省略可）}]` で、グラフが伸び終わったあとに、その値の周りに赤い囲みが描かれ、矢印が伸びて一言が出る
（注釈ごとに1.4秒ずつずらす。`at` を書けば台詞の秒に合わせられる。`bar`／`line` のみ）。**安全策**: 動かしたあと、最後は完成形で静止する（値は常に読める）。見本は `python3 kl_motion.py demo --kind line --out <出力>.mp4`。
**台詞に合わせた出現（2026-11-07-004）**: シーンに `"motion_cues": {"marker": 秒, "items": [秒, …], "chart": 秒}`（シーンの頭からの秒。省略可）を書くと、資料カードのマーカー・箇条書き、グラフの伸び始めをその秒に合わせる（台詞の `t0` との自動対応はしない。TTS の音声の長さを見て手で書く）。書かなければ従来の自動配置。
**引用箇所の拡大**: マーカーが引き終わった後、強調箇所が 0.7 秒かけて 1.07 倍まで少し拡大して等倍に戻る（最終フレームは等倍で静止画と一致）。指定の秒は「シーンの長さ − 3.5 秒」までに自動で切り詰める。
**そのほかの動き（`--no-motion` / `KL_NO_MOTION=1` で全部まとめて外せる）**:
- イラストシーン: 既存のゆっくりズームに加えて、明るさが±1.8%（周期7秒）で揺らぐ（`make_ken_burns(ambient=True)`）。構図は動かない。
- 話者フォーカス: 話している側の立ち絵を1.07倍、聞き手は0.94倍＋暗く（`kl_dialogue.FOCUS_ACTIVE`。本編のみ、Shorts は対象外）。
- 字幕: 出現の瞬間に3フレームのポップイン（0.88→0.95→1.04→1.0倍）。数字＋単位は黄色（`_KW_RE`）。タイプライター表示とキーワード指定の拡大は未実装（案: 台詞に `emphasis` を持たせる）。

**唯一の例外: `type`が`data`（グラフ・比較図）のシーンは常に完全静止
（`ken_burns="static"`）にする（2026-08-25追加）。** グラフをズーム/パンで
動かすと数値の位置関係が読み取りにくくなり不自然という指摘があった。
`kl_zoom_anchor.py`は`data`タイプのシーンをGemini Vision判定の対象から
外し（コスト削減にもなる）、無条件に`ken_burns="static"`を書き込む。
これに伴い`static`のfmpeg実装も、上記の「呼吸するような静止」から**完全な
静止に戻した**——グラフ専用になったことで、長時間クリップでも意図的に
動かさないことが正しい挙動になったため。**さらに旧`static`実装は
`KB_ZOOM_FACTOR*0.98`（約1.37倍）にズームインした状態で固定する仕様
だったため、グラフの端が見切れて分かりにくくなる不具合があった（2026-08-25、
実際に動画で発覚）。等倍(z=1.0、クロップなし)で完全に静止するよう修正した。**

**Shortsの`style: "chart"`カットも同じ理由で静止にする（2026-08-25）。**
本編の`data`シーンだけでなく、Shortsのチャート系カット
（`shorts[].scenes[].style === "chart"`）も同じ「ズームすると数値の位置
関係が読み取りにくい」問題があった。`gen_shorts_video()`が全カット一律
`zoom_in`を使っていたため見落としていた（本編側の修正時には気づかなかった）。
`style === "chart"`のカットだけ`static`（完全静止）を使うよう修正した。

**2人構図の`pan_zoom_out`にsmoothstepイージングを適用（2026-08-25、
SC側での改善をkagaku-lifeにも移植）。** 従来は線形補間だったため、
パン→ズームアウトのフェーズ切り替わり地点（60%地点）で速度が不連続に
ジャンプしカクついて見えていた。各フェーズをease-in-out（3t²-2t³）に
変更し、動き出し・フェーズ境界のどちらも速度ゼロで滑らかにつながる
ようにした。

**併せてズームインの「長時間クリップで途中静止する」バグを修正した
（2026-08-25発見）。** `KB_ZOOM_SPEED`固定速度だとクリップが約28秒を
超えると最大倍率(1.40x)に途中到達し、残り時間ずっとズームが完全静止して
「カクッと止まる」体感になっていた（kagaku-lifeは1シーンのナレーションが
長く、`context`/`finding`シーンで30〜45秒のクリップになりやすいため
顕在化しやすい）。`zoom_out`は元々クリップ全長に応じた可変速度で最後まで
動き続ける設計だったため、`zoom_in`も同様に「固定速度」と「クリップ全長で
割った可変速度」の遅い方を採用するよう`kl_video_gen.py`の`make_ken_burns`を
修正し、短いクリップ（ティザー等）の控えめな速度は維持しつつ、長い
クリップも最後まで途切れず動くようにした。

**`static`（完全静止）も同じ理由で「呼吸するような静止」に変更した
（2026-08-25）。** 従来の`static`はズーム倍率が完全な定数で、クリップ全体
（context/findingシーンで30秒超のことも）が一切動かない画面になっていた。
`KB_ZOOM_FACTOR`(1.40x)よりずっと控えめな`STATIC_ZOOM_FACTOR`(1.06x)まで、
クリップ全長をかけてごくゆっくりズームインするように変更し、「完全に
動かない」ではなく「常に緩やかに動き続ける」ようにした（zoom_anchorが
あればその焦点、なければ中心基準）。

### テロップ（`kl_telop_gen.py`、2026-08-21追加）

lamp-whisperの `lw_video_gen.py` テロップ機能（drawtext焼き込み）と同じ見た目・
**同じタイミング決定方法（Whisperによる音声解析）**を踏襲する。

**「Whisperは不要」という当初の判断は誤りだった（2026-08-21、設計を修正）。**
当初は「ナレーション文もTTS音声の長さも既知だから文字数比例でタイミングを
割り当てればよい」と考えたが、実際に生成した動画でナレーションとテロップの
タイミングが大きくズレていることが判明した。誤りは「テキストが分かっている
＝いつ発話されるかも分かる」という前提そのもので、実際の発話は句読点での
ポーズ・数字の読み上げ等でペースが不均一なため、文字数比例では実際の発話
タイミングと一致しない。LWと同じくWhisperで実際の音声を解析する方式に修正した
（LWとの違いは、kagaku-lifeはTTS音声が「ナレーション文をそのまま読み上げた
もの」であり食い違いが小さいことのみ。それでも書き起こし精度・数字表記の
揺れは残るため、LWと同じSequenceMatcherによる頑健なマッチングは踏襲する）。

- `plan` コマンド: 各シーンのナレーションを `MAX_LINE_CHARS`（20字。LWの17字より
  やや長め——kagaku-lifeの物語調ナレーションは1文単位で長めのため）ごとの
  カードに分割し、Whisperで実際の音声を解析してシーン内相対時刻
  （0=シーン開始）を割り当て、`scene.telop_cards` に書き込む。
  word_timestampsが取得できなかった場合のみ、文字数比例にフォールバックする。
- **数字（%等）の途中では絶対に分割しない**（2026-08-21、実際に「92」「2%」の
  ように数値が分断される問題が発生したため、分割位置が数字連続の途中に
  かかる場合は外側へずらす処理を追加した）。
- **janomeの生の形態素境界だけでは「だった」「でした」「ません」等の頻出
  助動詞・活用語尾の途中で分割されることがある（2026-08-25発見・修正）。**
  janomeはこれらを だっ+た、でし+た、ませ+ん…のように複数形態素に分割する
  仕様のため、その内部にmax_charsの境界がたまたま来ると不自然な位置で
  テロップが切れる（kl004で実際に発生）。個別の単語を都度
  PROTECTED_PHRASESに追加する場当たり的対応では際限がないため、助詞・
  助動詞のトークンは常に直前のトークンへ結合してから分割候補を計算する
  よう`_token_boundaries()`を一般化した（形態素境界ではなく文節境界に
  近いものになる）。kl004で0件まで解消したことを確認済み。
- `burn-test` コマンド: 動作確認用に、1シーンの画像+音声から静止画クリップを
  作りテロップを焼き込む（`kl_video_gen.py`本体が未実装のため、独立して
  テストできるようにした）。

**ffmpeg drawtextの`%`展開問題（2026-08-21発見・対処済み）:** ナレーションに
含まれる `%`（92%等の数値表現）を含むカードだけテロップが表示されない
問題が発生した。ffmpegのdrawtextはデフォルトで `%{...}` という展開記法を
解釈しようとし、単独の `%` があると "Stray %" 警告とともにその
drawtextフィルター自体が描画に失敗する。`expansion=none` オプションを
drawtextに追加し、`%` 展開を無効化することで解消した（成功率等の数値を
多用するこのチャンネルの内容上、必須の対処）。

**別件で発覚: シーン番号変更後の音声ファイル取り違え（2026-08-21）:**
テロップのタイミングがズレる原因を調査する過程で、`narration/S13.wav` の
中身が実際にはS16（別シーン）のナレーションになっていることが判明した。
これはティザーを1シーン→4シーンに変更した際のscene_id繰り下げ（+3）で、
一部シーンの音声ファイルが正しく再生成されないまま古い内容が残っていた
ことが原因。**シーン番号を変更した際は、画像だけでなく音声ファイルも
実際の中身（Whisper書き起こし等）で照合し、ファイル名の存在確認だけで
「再生成済み」と判断しないこと。** 全ナレーションを再生成して解消した。

**動作確認（2026-08-21、kl001のS13で実施）:** 数値を含む長いナレーション
（52.76秒、16カード）でplan・burn-testとも成功。「92%成功する一方で、
壊さずに安全にやり」のカードが実際の発話タイミング（16.57〜21.06秒）と
一致して表示されることを実際のフレームで確認した。

### エピソードJSONフォーマット（`episodes/kl{NNN}.json`）

SCのフォーマットを土台に、`references`（出典）と `protagonist`（使い捨ての生活者）
を追加した。ティザー（`teaser`シーンタイプ）は上記の通り本編`scenes`に組み込む形。
Shorts（`shorts`フィールド）は2026-08-21に追加した（経緯は下記）。

```json
{
  "episode_id": "kl001",
  "episode_title": "...",
  "youtube_title": "...",
  "youtube_description": "...",
  "youtube_tags": [...],
  "references": [
    {"title": "...", "authors": ["...", "..."], "year": 2024, "venue": "...", "url": "..."}
  ],
  "protagonist": {"name": "...", "age": 0, "job": "...", "gender": "female"},
  "narration_voices": {"persona": "...", "research": "..."},
  "thumbnail_prompt": "...",
  "hook_lines": ["...", "..."],
  "scenes": [
    {
      "scene_id": 1,
      "type": "teaser",
      "narrator": "persona",
      "duration_seconds": 8,
      "narration": "...",
      "image_prompt": "...",
      "ken_burns": "zoom_in"
    },
    {
      "scene_id": 2,
      "type": "hook",
      "narrator": "persona",
      "duration_seconds": 5,
      "narration": "...",
      "image_prompt": "...",
      "ken_burns": "zoom_in",
      "zoom_anchor": {"x": 0.5, "y": 0.5},
      "telop_cards": [{"lines": ["..."], "start": 0.0, "end": 2.5}]
    },
    {
      "scene_id": 4,
      "type": "finding",
      "narrator": "research",
      "reference_index": 0,
      "duration_seconds": 20,
      "narration": "...",
      "image_prompt": "...",
      "ken_burns": "zoom_in"
    }
  ],
  "shorts": [
    {
      "shorts_id": 1,
      "face_hook_image_prompt": "...",
      "scenes": [
        {"narrator": "persona", "narration": "...", "image_prompt": "..."},
        {"narrator": "research", "narration": "...", "image_prompt": "...", "style": "chart"},
        {"narrator": "persona", "narration": "...", "image_prompt": "..."}
      ]
    }
  ]
}
```

`duration_seconds` はSCと同じくフォールバック専用（音声なしシーン用）で、
音声ありシーンの実クリップ尺は生成されたナレーション音声の長さから決定する。
`references` は `topics_queue.json` の該当エントリ（title/authors/year/venue/url）を
そのまま引き継いで生成する（複数論文回は複数エントリ）。`protagonist` も
`topics_queue.json` の該当エントリにSTAGE4で生成済みの値があればそれを引き継ぐ。
`narrator` は `persona`/`research` の2値、`reference_index` は `finding`/`data`
シーンにのみ付与する（上記「ストーリー構成と2ナレーターボイス制」参照）。

**`scene.visuals`（1シーンの中の画像の列、2026-11-08〜。実装は `kl_dialogue.py` の `validate_visuals`・`visual_segments`、`kl_video_gen.py` の `make_visuals_clip`）:**
1シーンの中で、台詞の行に合わせて画像を替える。シーンは分けない（type・bgm_role・round_title・`verdict_from_line`・締めの固定文・初見レビューのハッシュはシーン単位のまま）。
使いどころの決まりは CLAUDE.md「構成 v4」と `/kl-new` STEP2「画面（v2）」6.。

```json
"visuals": [
  {"from_line": 1, "scene_image": true},
  {"from_line": 4, "image_asset": "photos/kl055_S05_b", "real_photo": true},
  {"from_line": 7, "source_card": {"kind": "press", "source": "…", "quote": "…", "items": ["…"]}, "reference_index": 0},
  {"from_line": 9, "chart": {"kind": "number", "source": "…", "title": "…", "value": 6, "unit": "社"}, "reference_index": 0},
  {"from_line": 12, "recap_card": {"title": "二人の答え合わせ", "items": ["論点1 …：手応えあり"]}},
  {"from_line": 15, "image_asset": "photos/kl055_S15_b", "real_photo": true}
]
```

- **種類（1要素にちょうど1つ）:** `scene_image`（シーン自体の画像。シーンに `image_prompt`／`image_asset`／`reuse_scene_id` のどれかが要る）、
  `image_asset`（`assets/{名前}.png`。写真 `photos/…` か固定背景 `base_cafe*`）、`source_card`・`chart`（シーン直下と同じ書き方。`reference_index` が references にあること）、
  `recap_card`（ふりかえり）・`step_card`（今日の一歩。過去回用で、2026-12-29 から新しい回では使わない）。まとめの2種は二人のまとめで、足元に「二人のまとめ（資料の引用ではありません）」が出る（`footer` で文を替えられる）
- **`from_line`:** 1始まりの行番号（`verdict_from_line` と同じ）。最初の要素は 1、昇順・重複なし、1〜行数
- **時間:** 境目は、その行の話し始め（`lines[].t0`）の0.3秒前（`VISUAL_XFADE` 0.6秒の半分）で、0.6秒のクロスフェードでつなぐ。
  音声の後（全行に `t0` がある）なら、`check` が1枚3秒以上（`VISUAL_MIN_SECONDS`）を確かめる
- **字数:** `recap_card`・`step_card` はタイトル1〜24字・1〜5行・1行26字（半角は0.5字）。`source_card` は quote 90字以内・items 5行・1行26字、`chart` は kind（bar/line/number）・source・title、bar／line は items 2〜8本
- **任意の項目:** `ken_burns`・`zoom_anchor`（写真・シーン画像）、`motion_cues`（カード。画像の頭からの秒）、`small_cast`（立ち絵を check と同じ小さい大きさにするか。カード・グラフ・まとめは既定で true）、
  `bg_asset`（カードの下にぼかして敷く素材。写真なら、そのクレジットをカードの足元の注記に足す）、`caption`（写真。初見レビュー用の plain に出る）
- **写真の動き:** `real_photo: true` の写真は `gentle_zoom`／`gentle_zoom_out`／`static` だけ（1.06倍まで。右上のクレジットを切らない）。それ以外を指定しても `gentle_zoom` に置き換わる
- **カードの静止画:** `python3 kl_dialogue.py cards --episode kl{NNN}` が `assets/cards/{ep}_S{NN}_v{k}.png`（k は1始まり）を描く。無いと `check` が止まる
- **使えない場所:** teaser（`check` で不合格）。visuals のあるシーンにシーン直下の `source_card`・`chart` を置かない（visuals の要素にする）
- **写真の記録:** `photos/` の素材（要素の `image_asset`・`bg_asset`）は `real_photo: true` と出所の記録 `assets/photos/{名前}.json` が要る。
  1シーンに複数の写真は `kl_photo_commons.py fetch|import --slot b` で `photos/kl{NNN}_S{NN}_b` に分け、`apply --slot b --from-line N` で visuals に入れる。
  Commons（`origin: commons`）はライセンスが PD・CC0・CC BY・CC BY-SA で、概要欄に写真の名前があること。取り込み（`origin: import`、`kind` は press／official／government）は
  `source_url`・`credit`・`terms`・`terms_url` と、透かし・有料ストックでないことの確認の印（`checked_no_watermark`・`checked_not_stock`）があり、概要欄にクレジットがあること（`check` が確かめる）
- **ファクトチェック:** visuals の `source_card`・`chart` も、`kl_fact_check.py` が `reference_index` の資料ごとに照合する
- visuals が無い回（kl031〜kl054）は、check の結果・plain・時刻表・カードの絵が従来と同じ

**Shorts画像の本編切り出し（2026-11-14、削減プラン項目J、kl057以降の既定）:** `kl_image_gen.py` は、Shortsのカットが参照する本編画像（`scene_id`）が「被写体1つの物語シーン」なら、本編画像から縦(9:16)を切り出して 768x1376 にする（AI生成なし）。切り出し位置は `zoom_anchor.x`（無ければ Gemini Vision の判定）。図・資料カード・固定素材・被写体2つ以上・被写体が端に寄る・切り出しがQA不合格の枚だけ、従来の「Geminiで縦に再構成」へ回す。実物の写真は従来どおり `kl_photo_commons`。`--no-shorts-crop` で無効、`--shorts-crop` でkl056以前にも有効。

**Shorts（`shorts`フィールド、2026-08-21追加）:** samurai-chroniclesが販促目的で
Shortsを別立てで作っているのに倣い追加した。当初は企画書に記載がないという理由で
除外していたが、離脱防止ティザーと同じ理由（チャンネルの認知拡大）で採用する
価値があると判断し撤回した。

- **既存の横長(16:9)本編画像からの切り出しは採用しない。** 本編の構図は
  キャラクターが画面の左右どちらかに寄って配置されることが多く、9:16で中央だけ
  切り出すと人物やグラフの一部が欠けることを実際の画像で確認したため。
- 各エピソードにつき `shorts` 配列（通常1本）を持たせる。**各カットは
  ティザーと同じく2〜3秒程度の短いフレーズに区切り、枚数を多め（5〜6枚
  程度）にしてテンポを出す**（2026-08-21改訂。当初3シーン・1文ずつの構成
  にしたところ1カットが4〜6秒と間延びしたため、短いフレーズに分割して
  枚数を増やした）。全体で「フック→本編のダイジェスト→CTA」という
  短い展開にする。**`image_prompt` はShorts専用に縦構図を意識して新規に
  書く**（本編のシーンを流用する場合も、9:16で人物が中央に収まるよう
  文言を調整する）。
- `kl_image_gen.py` は `shorts` 配下のシーンを生成する際、
  `types.ImageConfig(aspect_ratio="9:16")` を指定する（`gemini-3.1-flash-image`は
  `image_config.aspect_ratio` でアスペクト比を直接制御でき、実際に768×1376
  （ほぼ9:16）で生成されることを確認済み）。本編・サムネイルは指定なし
  （モデルのデフォルトの横長比率、実測1408×768）のまま。
  `gemini-nano-banana-2.1`（2026-10-07移行）でも9:16指定は768×1376で生成されることを確認済み。
  横長のデフォルトは1376×768に変わった。
- **チャート系のカットには `"style": "chart"` を付与する（2026-08-21追加）。**
  Shortsのシーンは`type`を持たないため、`kl_image_gen.py`はデフォルトで
  常にBASE_CONTEXT（物語調）を使う。棒グラフ・図解等のカットにこの指定を
  忘れると、本来CHART_CONTEXTで描くべき図がBASE_CONTEXTの演出的な
  スタイル（部屋の背景等）に埋もれてしまう問題が実際に起きたため、
  `style: "chart"` があればCHART_CONTEXTを使うようにした。
- `narrator`・`narration_voices` は本編と共通のものを使う。

**Shorts冒頭の「フックテキスト」（`hook_lines`、実装済みだが2026-09-06まで
無記載だった）。** `episodes/kl{NNN}.json`のトップレベル（`shorts`の外）に
`hook_lines`（配列、2行）を持たせると、`kl_video_gen.py`のShorts生成が
冒頭クリップに大型テキスト（ヒラギノ角ゴシックW8相当の白文字・黒縁取り）を
焼き込む。samurai-chroniclesの`shorts_hook_lines`を踏襲した仕組みで
kl001〜kl012では実際に使われていたが、CLAUDE.md自体に記載が無かったため
STEP2生成時にkl006・kl013・kl014の3話で漏れる事故が起きていた（2026-09-06、
Fable監査の過程で発覚）。**STEP2でのエピソードJSON生成時、`hook_lines`
（2行、Shortsの冒頭で画面に大きく表示される煽り文。日本語1行あたり目安10〜16字
程度、短く強いフレーズにする）を必ず含めること。**

**Shorts冒頭の「顔アップフック」（`shorts[].face_hook_image_prompt`、
2026-09-06追加）。** kl_analytics_report.pyによる実データ分析で、公開済み
エピソードのトラフィックの9割以上がYouTubeのShortsフィード（おすすめ表示）
経由であることが判明した。samurai-chroniclesは既にこの前提でShorts設計
（`shorts_face_image_prompt`：冒頭0秒目専用の顔アップ画像で視聴者の
スクロールを止める）を確立しており、同じ設計をkagaku-lifeにも移植した。

- `shorts[].face_hook_image_prompt`: 主人公の顔の**極端なクローズアップ**
  （額から顎まで、画面のほとんどを顔が占める構図）を指定する。感情は
  安堵・喜び・驚き等、このエピソードの核となる温かい感情を具体的に指定する
  こと（SCの顔アップは「冷徹な計算」のような硬い表情だったが、kagaku-life
  のBGMルール「温かく・希望が持てる」トーンに合わせ、そのような硬い・
  暗い感情は避ける）。文字は入れない（他の`image_prompt`と同じく"no text"）。
- `kl_image_gen.py`が`shorts{M}_S00_face.png`として生成する（専用の
  `FACE_HOOK_CONTEXT`スタイルを使用、BASE_CONTEXTと同じ画風だが極端な
  クローズアップ・強い感情表現を追加指定）。
- `kl_video_gen.py`のShorts生成は、このファイルが存在すれば冒頭2秒の
  無音カット（ナレーションなし、ゆっくりズームイン）として自動的に
  差し込み、その2秒間に`hook_lines`を焼き込む。存在しない場合は従来通り
  最初のシーン画像にhook_linesを重ねるだけの旧動作にフォールバックする
  （必須フィールドではない。ただし新規エピソードでは付けることを推奨する）。
