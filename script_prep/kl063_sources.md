# kl063 資料の確認（台本の根拠）— 企画担当ミア

作成: 2026-11-30。確定した問い: 「秘書AIが何社からも出そろった。一つで家の用事も仕事も全部まかなえる？ それとも頼み分ける？」
（reversal／myth_buster／予想 大輔 soon・沙織 pending）

**取得方法:** 原文は curl で HTML をそのまま取り、タグを外したテキストから抜き出した（要約モデルを通していない）。引用は一字一句（英語はそのまま）。
動画（T1）は、(a) Gemini に YouTube の URL を2回読ませ、(b) 食い違った数字だけ、内蔵ブラウザで動画をその秒に止めて画面を目視した。**(a) の Gemini の要約は2回で数字・勝者が食い違った（下の表）。台本は (b) の目視と記事本文だけを根拠にする。**
「強さ」の目安: A=発表元の公式（その製品について）／B=第三者の実測・試用（少人数）／C=個人の感想・二次情報／×=使わない。

---

## 0. 台本への影響（先に読む）

1. **驚き「全部に勝つAIは無い」は原文で支えられる（B）。** 記事の題が「No Universal Winner」。動画の最終結果の画面では、9つ（8つ＋おまけ1つ）の用事の勝者が Grok 3・Muse 3・Dot 1.5・Duet 0.5＋おまけ1 に分かれ、総合1位の Grok でも勝ったのは3つ。
2. **ただし、点数（93%・89%・88%・79%）は「誰が、どう付けたか分からない点」。** 筆者自身が「点の付け方の式は作っていない。持ち運べる成績ではない」と書き、動画でも「どう付いたか自分でも分からない、Claude がそう言った」と言っている。さらに Muse は接続していない2課題を「対象外」にして、分母が 120（他は 160）。**グラフにするなら「勝った用事の数」にし、% は出さないほうが安全**（7 を参照）。
3. **Gemini Spark は今「Gemini タスク」という名前で、日本では有料契約なしで使える（A、Google 公式ヘルプ）。** 申し送りの「有料向けであることも言う」は**今の公式と食い違う**（7/29 の日本ブログ時点では Pro 向けだった）。台詞では「7月に有料向けで始まり、今は名前がタスクに変わって、日本では無料でも使える」と言うのが正確。→ 無料の next_step の候補が Muse と Gemini タスクの2つになる。
4. **日本語の YouTube に、すでに同じ型の比べっこがある（競合）。** 「ニュースのミカタ」の【無料AI秘書】Muse と Gemini タスクの6番勝負（約6.1万回・5日前）と、dots・Muse・Grok Bot の比較（約6.2万回・3週間前）。前者の結論も「資料や動画は Muse、仕事の実務は Gemini タスクと使い分け」。**「比べっこで勝敗」だけでは既視感が出る。** 本回の差は、(i) 4社の比べっこ、(ii) 「使い続けた人が何を残し、何をやめたか」（T2〜T4、日本の50代の体験記）、(iii) 決め手が性能より「すでに払っている契約」だったこと、に置くとよい。問いは変えなくてよい（理由は末尾）。
5. **T2 の「一番磨かれた」は、製品ではなく「発表（ローンチ）」についての言葉。** 原文 "most polished agent launch I've seen"。台詞は「今まで見た中で一番よくできた『出だし』」「一番ていねいに作られた発表」程度にとどめる。
6. **利用者2人の結論は「頼み分け」より「すでに払っている契約のものを使え」。** Doser・Makelky（T4）とも。これは沙織側の材料（使い分けの基準は用事ではなく財布、という返し）にも、大輔側の「一つにまとまっていく」材料（Makelky "one app and one main feed"）にもなる。
7. **危ない点:** Muse のデータが広告に使われるという T4 の発言は、Meta 公式（「広告システムと共有しません」）と逆。**台本で使わない。** Reuters の件も使わない（「報道があった」まで、と申し送りどおり）。Grok Bot は日本で使えるか公式に確認できない。

---

## 1. T1 How I AI の比べっこ（Claire Vo、2026-10-29）

- 記事: https://www.chatprd.ai/how-i-ai/grok-vs-dot-vs-muse-vs-claude-duet-nine-tasks-four-agents-no-universal-winner
- 動画: YouTube ID **hnCoQ5wB-GU**（チャンネル How I AI、題 "I tested 4 AI agents on 9 real tasks. Here’s who won."、公開 2026-10-29。oEmbed と記事内の埋め込みで確認）
- 確認できた範囲: 記事は全文。動画は Gemini の要約2回（食い違いあり）＋**内蔵ブラウザで 08:20 前後（スコアボード）と 30:25 前後（最終結果）の画面を目視**。動画のそれ以外の場面は目視していない。

### 1-1. 筆者の利害・条件（台詞で必ず添える）

| 事実 | 原文 | 強さ | 言える／言えない |
|---|---|---|---|
| 筆者の自社製品 | "Make a ChatPRD Product Intelligence launch video."（9課題の1つ）／ページ全体が ChatPRD のサイト（"Try ChatPRD free"） | A（ページそのもの） | 言える:「試した人は自分の会社の製品も持っていて、課題の一つはその宣伝動画」 |
| スポンサー | "Thanks for supporting How I AISponsors WorkOS … Firecrawl" | A | 言える:「番組にはスポンサーもついている」。言えない: スポンサーが結果を左右した |
| 統制された試験ではない | "So this was a practical comparison of my setups, not a controlled model evaluation." | B | 言える:「一人が自分の環境で試した比べっこ。厳密な試験ではない」 |
| 点の付け方 | "The reported 93% for Grok and 79% for Duet came from that scoring process; I did not establish a transparent scoring formula. Treat them as summaries of this run, not portable performance statistics." | B | 言える:「点数の付け方は本人も式を決めていない」。**言えない:「Grok は93点の性能」** |
| 動画での同じ趣旨 | 30:15ごろ（Gemini の書き起こし、目視ではない）"I don't actually know how these scores work, but Claude told me it's true." | C | 記事の原文で足りるので、こちらは使わない |
| 接続条件の差 | "Muse didn’t have Slack or GitHub connected. Claude only had my work calendar for the family newspaper. Existing memories differed, and using different operator agents introduced another variable." | B | 言える:「つないでいたアプリも、覚えていることも、AIごとに違った」 |
| 接続の差が賢さの差に見える | "When several agents have different email accounts and connectors, apparent differences in intelligence can really be differences in access." | B | 言える:「賢さの差に見えて、実はつながっている先の差かもしれない、と本人が書いている」 |
| 操作も別のAIにやらせた | "Claude ComputerUse ran Dot; Codex operated Grok Bot, Muse, and Claude Duet." | B | 台詞には不要（細かい）。聞かれたら「操作も別のAIにやらせた」 |
| 時期 | Doser（T4）: "She ran it in Duet's first week, before Anthropic added Claude Code sessions to the app." | C | 言える:「Duet は出て1週目に試された」程度。T1 の原文には「1週目」の記載なし |

### 1-2. 9つの用事と勝者（記事本文＋最終結果の画面を目視）

最終結果の画面（動画 30:25 前後、目視）の各カードの勝者と、記事の該当文。**画面では8課題＋「BONUS: LAUNCH VIDEO」の9枚。記事は "nine tasks"。**

| # | 用事（記事の列挙原文） | 勝者（画面） | 記事の原文（勝敗の根拠） |
|---|---|---|---|
| 01 | "Draft a Slack reply." | DOT | "Dot, however, asked whether the event was remote and whether I would be paid." ／ "Muse couldn’t participate because I hadn’t connected Slack; that was a setup failure, not evidence that it couldn’t draft a reply." |
| 02 | "Cut a short-form video." | MUSE | "Claude Duet wouldn’t download the video, so it failed before editing began." ／ "Muse … stronger pacing. … I preferred its clip." |
| 03 | "Fix a Sentry bug." | CLAUDE と DOT（同点） | "Muse couldn’t work on it because I hadn’t given it GitHub access." ／ "This was a win for Dot and Duet, with extra credit to Claude for the additional bug." ／ Grok: "It loosened validation" |
| 04 | "Make a How I AI thumbnail." | GROK | "Grok also won the thumbnail task." |
| 05 | "Triage my inbox." | GROK | "For me, Grok’s document was the best working surface." |
| 06 | "Build a family newspaper." | MUSE | "Muse made the most appealing family artifact" ／ Duet: "Claude produced a Markdown outline after finding it lacked the relevant calendar access." |
| 07 | "Explain a physics question to my fourth grader." | MUSE | "All four agents correctly answered … Muse responded in approximately half a second, by my observation" |
| 08 | "Shop for shoes." | GROK | "Grok found good options; Muse came close with some steering. Claude repeatedly encountered blocked shopping sites" |
| BONUS | "Make a ChatPRD Product Intelligence launch video." | CLAUDE | "Claude Duet delivered the most complete result." ／ Muse: "lacked access to my repository … and made things up." |

**まとめの原文（記事）:**
- "Grok won thumbnails, inbox to-dos, and shoe shopping. It was my best broad work agent in this run."
- "Muse was my favorite for the family newspaper, quick explanations, and short-form content. Missing business connections limited what I could test."
- "Dot stood out on the Slack reply and code fix."
- "Claude Duet did strong bug work and made the best launch video."
- "For broad work coordination, I would start with Grok Bot. For household tasks and lightweight creative work, I would start with Muse. For coding, I would still go directly to Codex or Claude."
- 見出し: "The verdict: delegate by job, then inspect the handoff"

台詞で言える: 「同じ9つの用事を4つの秘書AIに頼んだら、全部で一番になったAIは無かった。総合1位でも、勝ったのは9つのうち3つ」「家の用事は Muse、仕事の段取りは Grok、と本人は頼み分けを勧めている」
言えない: 「Muse は家庭向けに優れていると証明された」（1人・1回）。「Duet は最下位＝性能が低い」（初週・条件差・点の式なし）

### 1-3. 総合の点（画面を目視。小さい字は読める範囲）

最終結果の画面（30:25 前後）: 
| 順位 | 名前 | % | 点 | 画面の小さい行 |
|---|---|---|---|---|
| 1 | GROK | 93% | 148 / 160 | Quality 32 / 40 · 3 task wins |
| 2 | MUSE | 89% | 107 / 120 | Quality 24 / 30 · 3 task wins |
| 3 | DOT | 88% | 141 / 160 | Quality 25 / 40 · 1.5 task wins |
| 4 | CLAUDE | 79% | 126 / 160 | Quality 22 / 40 · 0.5 task wins + bonus |

画面の説明枠（目視）: "WHY MUSE IS #2: Its two misses, the Slack reply and the bug fix, needed Slack and GitHub, which were never connected. Those count as N/A, not fails. On the 6 tasks it ran, Muse averaged 4.0 out of 5 on quality (Dot 3.1, Grok 4.0, Claude 3.3), won 3, and was fastest on 4."
（"6 tasks" は画面の表記どおり。スコアボードの 7/9 と数が合わない理由は確認できていない）

**Gemini 要約との食い違い（使わない理由）:** 1回目は Grok 111/120・Muse 107/120・Dot 106/120・Claude 95/120、01 の勝者 Dot。2回目は Grok 93/100・Dot 88/100、01 の勝者 Grok。どちらも目視の画面と合わない。**台本は上の目視の値だけ。**

**記事と画面の食い違い:** 記事本文は Grok 93% と Duet 79% しか書いていない（Muse 89%・Dot 88% は画面だけ）。矛盾ではないが、% を出すなら「動画の画面」が出典になる。

### 1-4. 許可を求めた回数・できた課題数（スコアボード画面、08:20 前後を目視）

画面の表（行の名前は左端が切れていたが、並びは DOT・GROK・MUSE・CLAUDE。Gemini 要約2回とも同じ並び）:
| | TASKS DONE | TIME, TIMED TASKS | FASTEST FINISHES | STEERS | ASKED BEFORE ACTING |
|---|---|---|---|---|---|
| Dot | 9 / 9 | 29–57 min (9 timed) | 2 | 2 | 1 |
| Grok | 9 / 9 | 51–55 min (9 timed) | 3 | 5 | 1 |
| Muse | 7 / 9 | 21–26 min (6 timed) | 4 | 6 | 1 |
| Claude | 7 / 9 | 12–20 min (3 timed) | 0 | 2 | 4 |

記事の原文: "Duet was also slow and asked for permission four times, compared with once for each of the others. I want appropriate control, but repeated approval requests can turn delegation into supervision. Muse’s sidebar for permission requests was a useful interface choice."
言える:「Duet は許可を4回聞いた。ほかは1回ずつ」（A に近い B。記事と画面が一致）。言えない:「Duet は慎重すぎて使えない」

### 1-5. Muse が参加できなかった課題と理由

- 01 Slack の返信: "Muse couldn’t participate because I hadn’t connected Slack; that was a setup failure, not evidence that it couldn’t draft a reply."
- 03 バグ修正: "Muse couldn’t work on it because I hadn’t given it GitHub access."
- 動画の画面: "Those count as N/A, not fails."
言える:「Muse は Slack と GitHub をつないでいなかったので、2つの用事には参加していない。本人も『できないという証拠ではない』と書いている」
（Duet の失敗は参加はしたうえでの失敗: 動画を落とせない・仕事用の予定表しかなかった・買い物サイトに入れなかった）

---

## 2. T2 Lenny's Newsletter / How I AI（Claire Vo、2026-10-21）

- URL: https://www.lennysnewsletter.com/p/claude-duet-is-beautiful-i-still （動画 YouTube ID **HYb5w4PfPZM**、題 "I tested Claude Duet. Is it worth switching from Grok Bot?"）
- 有料の壁: **このページは番組の紹介文と章立てで、有料の壁は見当たらなかった。** 本文の大半は動画で、"Transcript" ボタンの中身（書き起こし）は取得していない。動画の中身は確かめていない。

| 事実 | 原文 | 強さ | 言える／言えない |
|---|---|---|---|
| 題 | "Claude Duet is beautiful. I still forgot to use it" | B | 言える:「題は『Duet は美しい。それでも使うのを忘れた』」 |
| 一番磨かれた | "It's the most polished agent launch I've seen: thoughtful onboarding, task lists, first-class artifacts, and Slack-style channels." | B | 言える:「今まで見た中で一番ていねいに作られた出だし（発表）」。**言えない:「一番よくできた秘書AI」**（launch についての言葉） |
| 磨きでは足りない | "But polish isn't enough when you're competing with every other personal agent for attention." | B | 言える:「でも、ほかの秘書AIと取り合いになると、磨きだけでは足りない」 |
| 試した用事 | "I put it to work on my inbox and Slack, my sales pipeline, a Google Docs sales deck, a launch video, and finding Warriors tickets for my kids" | B | 言える（用事の例として） |
| 止まった用事 | 章立て "Where it fell short on real tasks, from inbox triage to sales decks to launch videos" | B（章の見出しのみ） | 言える:「受信箱の整理、営業資料、動画で止まった、と章立てにある」。中身の詳細は未確認なので言わない |
| 使わなくなった理由① | "Why a “proactive” agent that never nudges you is a growth problem" | B（見出し） | 言える:「先回りのはずなのに、向こうから声をかけてこない」 |
| 理由② | "How model latency kills your willingness to work with an agent synchronously" | B（見出し） | 言える:「返事が遅いと、その場で一緒に使う気がなくなる」 |
| 理由③ | "Why missing desktop and multiplayer support keeps it out of my working stack" | B（見出し） | 言える:「パソコン版が無い、仲間と一緒に使えない。だから仕事の道具に入らない」 |
| 誰向けか | "is pitched at small business owners and busy professionals" | B（Anthropic 公式とも一致） | 言える |
| 注意 | T1 と同じ筆者。題の「使うのを忘れた」は、本人が別に Grok Bot と Muse を使っていたこと（T1）と合わせて読む | — | 言えない:「試した人は秘書AIを使い忘れる」（一般化） |

---

## 3. T3・T4 の原文

### T3 Android Authority（Stephen Radochia、2026-11-14）
URL: https://www.androidauthority.com/i-used-meta-muse-and-chatgpt-dots-3733591/

| 事実 | 原文 | 強さ | 言える／言えない |
|---|---|---|---|
| Muse を残す | "I’ve used Meta Muse and ChatGPT Dots, and I’ll be sticking with the former (for now)." | B | 言える:「両方試して、Muse を残すことにした（今のところ）」 |
| 料金が決め手 | "Any conversation comparing Muse and ChatGPT’s Dots has to start with the obvious — price." | B | 言える |
| dots は Pro 月100ドル | "to access a Dot, I need a ChatGPT Pro account, which starts at $100 a month. I was hoping people could access Dots with a Plus subscription, but that’s not currently the case." | B | Pro 月100ドルは言える。**「Plus では使えない」は OpenAI 公式（一部の Plus に段階提供）と食い違う。言わない** |
| 料金が見方をゆがめる | "It’s a major consideration, and it absolutely skews my view of the two products." | B | 言える:「料金の差が、自分の評価をゆがめていると本人も書いている」 |
| 出来は同程度 | "I started out by giving my Dot the same tasks as Meta Muse. … I found it does the job just as well as Muse." | B | 言える:「同じ用事をやらせたら、出来は同じくらいだった」 |
| dots の方が多才 | "I may prefer Muse’s aesthetics, but there is no doubt that my Dot is more versatile." | B | 言える |
| 予約はまだ任せない | "I wouldn’t quite trust Muse yet to complete the bookings, but it did send me straight to the reservation pages for the hotels I wanted." | B | 言える:「予約の最後までは、まだ任せない」 |
| 無料が強み | "the one I’m sticking with the most and recommend for most users is Muse. … it’s currently free, which is a huge advantage for users new to AI agents." | B | 言える |
| 期間 | 記載なし | — | 「何週間使ったか」は言えない |

### T4 Ryan Doser・Aaron Makelky（2026-11-13、**2人で1つの情報源**、同じポッドキャストの回の書き起こし記事。紹介リンク・自社商品の宣伝あり）
URL: https://ryandoser.com/best-personal-ai-agent/ ／ https://aaronmakelky.com/blog/best-ai-personal-assistant

| 事実 | 原文 | 強さ | 言える／言えない |
|---|---|---|---|
| Duet を毎日の道具に・dots をやめた（Doser） | "After weeks of real work, the best AI personal assistant for me is Claude Duet, and I've stopped using ChatGPT Dots even though it still beats Duet on voice." | B | 言える:「数週間使って、仕事の毎日の道具は Duet。dots は使うのをやめた（声のやりとりは dots が上と認めつつ）」 |
| daily driver | "Claude Duet … It's my daily driver." | B | 同上 |
| dots をやめた理由 | "I ran a dot before Duet was polished, and I've since stopped using it. Dots still wins two things: its Slack integration works extremely well, and its voice mode beats Duet's." | B | 言える |
| Duet の朝のまとめ等（Doser の予定表） | "Duet log and morning brief | Daily | Logs what it did and learned to a GitHub repo, and briefs me each morning" ／ "Receipt saver | Every receipt or invoice email | Files it in a Google Drive folder, labeled with the name and date" | B | 言える:「毎朝のまとめ、届いた領収書の整理を任せている」（週報は "Client report | Mondays" で顧客向けの週次報告） |
| Grok Bot を主役から外した（Makelky） | "Around November 3, he says his rate limits dropped to about 25 to 30% of what they had been, low enough that he couldn't run his business through it."（Doser 記事）／ "There's no way you could run your business or do all of your work through Grok Bot on the highest paid plan. I know because I have been."（Makelky 記事） | B | 言える:「月200ドルの一番高いプランでも、使える量が3割ほどに減って、仕事の主役から外した」。言えない: 会社が上限を下げたと確定（本人の体感＋他の利用者の報告） |
| Muse を仕事にも家族にも（Makelky） | "For four and a half days I've been going crazy with Muse. I have automations, it was checking inboxes, I had it code stuff" ／ "A family dashboard with everything my kids and family have on the calendar this week: who's picking who up and who's dropping them off." | B | 言える:「Muse を4日半、仕事にも、家族の送り迎えの予定表にも使った」 |
| **結論: すでに払っているものを使え** | Makelky: "In the subsidized era, use the one you're already in. Don't go get a Claude subscription because of Duet." ／ Doser: "The best AI personal assistant is usually the one tied to a plan you already pay for." | B | **言える（論点の材料として重要）:「2人の結論は『用事ごとに選べ』ではなく『すでに払っている契約のものを使え』」** |
| 一つにまとまっていく見通し | Makelky: "The vision is doing all of this by talking to your phone … with one app and one main feed." ／ "Everybody's moving toward an always-on assistant that's proactive, with a single interface." | B | 言える（大輔側の材料）:「使っている人自身は、いずれアプリ一つ、画面一つにまとまる方向だと見ている」 |
| 乗り換えに備える | "Do some sort of weekly export so you can rebuild it somewhere else." | B | 言える（next_step の発想に使える。ただし GitHub 等の手段は視聴者向けでない） |
| ×Muse のデータと広告 | Doser: "your data can feed Meta's ad network across Instagram and Facebook." | × | **使わない。** Meta 公式は「Muse は、利用者の会話や仮想マシン内のデータを Meta の広告システムと共有しません」（P2）。食い違い |
| ×Duet は米国だけ | Doser: "Duet is US-only for now" | × | 古い。Anthropic ヘルプは日本を含む5か国（5-3） |

---

## 4. 日本の利用者の試用報告

**見つかった（Muse）。Gemini タスク（Spark）の日本の個人の体験記は、まとまったものは見つからなかった。**

| # | URL | 誰 | 原文 | 強さ | 言える／言えない |
|---|---|---|---|---|---|
| J1 | https://library.libecity.com/articles/01M706EKWD6KBNN7AKSQ7ZVKE3 | 50代、整形外科クリニック勤務、2026-11-04から約1週間（リベシティのノウハウ図書館。未ログインで本文が読めた） | 「私は50代で、整形外科クリニックに勤務しながら、リベシティのノウハウ図書館で記事を書いています。」／「これまでChatGPTやClaudeを日常的に使ってきましたが、MetaのAIエージェント「Muse」を使い始めたのは、2026年11月4日です。」 | C（1人の体験） | 言える:「日本でも、50代の方が1週間使った体験記を書いている」 |
| | | | 「Museとマネーフォワード MEを連携し、家計の振り返り表を作りました。」 | C | 言える（本人の報告として）。公式の連携開始の発表は確認していない（P2 は「連携を進めて参ります」） |
| | | | 「一方、毎日のGmailサマリーは「また後で」と保留にしています。」 | C | 言える:「毎日のメールのまとめは、保留にした」 |
| | | | 「ChatGPTやClaudeで話してきた内容を、必要なものに絞って文章にまとめ、Museに渡しました。」 | C | 言える（引っ越しの工夫） |
| | | | **「もちろん、これは約1週間使った私個人の印象です。それぞれのAIには特徴があるので、目的に合わせて使い分けていきたいと思います。」** | C | **言える:「日本の体験者も『目的に合わせて使い分けたい』と書いている」。問いの「頼み分ける」側の生の声** |
| | | | 「患者さんの氏名や診療情報など、仕事上の秘密に関わる内容は渡しません。」 | C | 言える（渡さないものを決める、の例） |
| J2 | https://library.libecity.com/articles/01M5MJ3D1GS2ZT8AJYBN8TB9YM | 公開初日に試した人（ふじこ氏） | 「もちろん有料プランもあります（Power 月2,799円／Maximum 月13,990円、2026年10月24日時点）が、最初は無料で十分です。」 | C | 日本円の値段は**本人の画面の報告**。公式ページはドル表記（5-1）。言うなら「日本の利用者の報告では月2,799円から」 |
| | | | 「dotsでは声で会話ができていたので…実際に聞いてみたら、Museには電話のように声でライブ会話する機能がありませんでした。」 | C | 10/24 時点の話。その後 Muse に音声が入ったという T4 の発言もあるので、**使わない** |
| J3 | https://blogs.itmedia.co.jp/agile/2026/11/meta_muse_review_20261104.html | 技術者のブログ（ITmedia オルタナティブ・ブログ、2026-11-04） | 「数日使ってみたら、予想以上に仕事が頼める。」／「外部への送信や接続は都度承認、という設計は、使ってみると単なる安全宣言ではなく運用そのものだった。」 | C | 技術寄りすぎる。承認の実感の一言としてなら可。紹介コードの勧誘あり |
| J4 | YouTube「ニュースのミカタ」 mPY1uedu00U【無料AI秘書】Muse と Gemini タスク、どっちが使える？（約6.1万回、5日前） | 日本の解説チャンネル（**競合**） | Gemini の要約（目視していない）: 6番勝負で Muse 4勝・Gemini タスク 2勝、採点は Claude。結論「資料や動画を作るときはMuse 仕事の実務ではGeminiタスクと使い分けることをおすすめします」 | C（未確認） | **根拠にしない。** 既視感の確認用（0 の 4）。同チャンネルに dots・Muse・Grok Bot 比較（e-BXxXexA58、約6.2万回、3週間前）もある |

---

## 5. 各製品の公式の事実（台本で使うものだけ）

### 5-1. Meta Muse（A）
- 何をするか（P2 日本公式 https://about.fb.com/ja/news/2026/10/muse-personal-ai-agent-launches-in-japan/）:「やるべきことをMuseに伝えるだけで、Museが計画を立て、必要な作業を進めます。」／「利用者がアプリを閉じた後も作業を続け、状況に変化があったときや、メールの送信、商品の購入など承認が必要になったときに通知します。」
  → 耳で分かる一言:「やることを伝えると、計画を立てて、アプリを閉じても進めてくれる秘書AI」
- 日本: 「Metaは10月23日（日本時間）より、パーソナルAIエージェント「Muse」の日本での提供を開始します。」
- 料金の入り口: P2「多くの基本的な機能は無料で利用でき、さらに活用したい方向けにはサブスクリプションプランもご用意しています。」
  Meta ヘルプ（内蔵ブラウザで本文を開けた。https://www.meta.com/ja-jp/help/subscriptions/1021145227643680/ 、1週間前更新）:「Museは使用制限付きで無料で利用できます。」「Powerプラン($20/月)」「Maximumプラン($100/月)」「MuseおよびMuseサブスクリプションは、試験運用中につき提供地域が限定されており、まだご利用になれない場合があります。」
  → 言える:「無料で始められる。たくさん使うなら月20ドルから」。日本円は公式で未確認
- 承認と禁止: P2「Museは利用者のパスワードや支払い方法を確認できず、メールの送信や商品の購入など重要な操作の前には利用者本人に確認します。利用者は、Museが行った操作や今後行う予定の操作の履歴を確認できます。」
- 広告: P2「Museは、利用者の会話や仮想マシン内のデータをMetaの広告システムと共有しません。」
- 接続: P2「これにはGmail、Googleカレンダー、Instagramなどが含まれ」／「「メルカリ」…「マネーフォワード ME」、「チケットぴあ」のサービスと連携を進めて参ります。」
- 暮らしの例（P1 英語 https://about.fb.com/news/2026/09/introducing-muse-personal-ai-agent/）: "It can turn a recipe reel the person saved on Instagram into a grocery list, suggest a menu for their dinner party, and remember their friends’ dietary restrictions before it sends the invites."

### 5-2. OpenAI dots（A）
- 何をするか（P4 https://openai.com/index/introducing-dots/）: "Powered by GPT‑6 Astra, they have their own cloud computer, learn from feedback over time, and can work towards your goals 24/7. Through our ecosystem of plugins, they can readily connect to over 4,000 apps"
  → 一言:「ChatGPT の中にいて、仕事の目標に向けて24時間動く秘書AI。4,000以上のアプリとつながる」
- 対象（P5 https://help.openai.com/en/articles/20001530-getting-started-with-your-dot）: "Dots are available in ChatGPT to Pro and selected Plus users aged 18 and older in markets excluding the European Economic Area, Switzerland, and the UK." ／ "If you change your subscription to Plus from Pro, you will lose access to your dot."
  → 日本: 除外地域に入っていないが、**日本を名指しした記載は無い**。「日本も対象地域から外れてはいない」まで
- 料金: 公式発表 "Your first dot is included in your Pro or Business Premium plan at no extra cost." Pro が月100ドルからなのは T3・T4 の記載（OpenAI の料金ページ本文は今回開いていない）
- 承認・禁止（P6 https://help.openai.com/en/articles/20001529-dots-privacy-security-and-safety-faqs）: "The most sensitive actions like changing a password or transferring money require you to take over so you can complete them yourself." ／ P4 "Custom Rules let you allow specific actions, require approval, or block them."
- 先回りの例（P4）: "an early tester’s dot noticed he’d forgotten to invoice a publication, prepared the invoice, and sent it after his approval."

### 5-3. Anthropic Claude Duet（A）
- 何をするか（P7 英語 https://claude.com/resources/articles/claude-duet）: "Each morning, it sends you a short brief on the most important items across your connected apps. Throughout the day, it keeps tabs on those apps and messages you only when something needs your attention."
  → 一言:「毎朝まとめを届け、大事なことがあれば向こうから知らせる、仕事向けの秘書AI」
- 誰向け: "We built Claude Duet for professionals and small business owners with more on their plates than they can track."
- 個人の用事は弱いと自分で書く: "We built its core functionality around work, so personal errands, such as booking tickets, aren’t quite as strong, and it can’t yet show you its browser."
- 確認の間隔: "Claude Duet checks your connected accounts every few hours, because checking nonstop would use up your plan’s limits much faster."
- 承認・禁止: "before it sends a message, makes a payment, signs a document, or deletes anything, it shows you exactly what it’s about to do and waits for your approval. A few things are off-limits even with your approval, like trading securities or moving money between accounts."
- 日本（P8 ヘルプ https://support.claude.com/en/articles/17631495-get-started-with-claude-duet 、今週更新）: "Claude Duet is available through a waitlist as a research preview for users on Pro, Max, and Ultra plans in the US, India, Indonesia, Brazil, and Japan." ／ "Invitations go out in waves, so joining the waitlist doesn't guarantee a specific date."
  → 言える:「日本も対象。ただし有料プランの人が順番待ちで招待される」
- 料金: "During the research preview, Claude Duet is included with Pro, Max, and Ultra plans at no extra cost." ／ "Work it does in the background, like the morning brief and check-ins, also counts, so you may reach your limits sooner than with chat alone."
- できないこと: "It doesn't make phone calls or send text messages to other people."
- 接続: "such as Gmail, Google Calendar, Google Drive, Slack, QuickBooks, HubSpot, Docusign, and Calendly"

### 5-4. Google Gemini タスク（旧 Gemini Spark）（A）— **申し送りと食い違い**
- 日本公式ブログ（P9 https://blog.google/intl/ja-jp/company-news/technology/gemini-spark-comes-to-japan/ 、2026-07-29）:「今後数週間以内に 、日本の Google AI Pro のユーザーを対象に順次提供予定の Spark は、パソコンを閉じているときやスマートフォンがロックされているときでも、バックグラウンドで動作します。」／「お金の支払いやメールの送信といった重要なアクションを実行する前に、必ず事前に確認するように設計されています。」
- 条件で動く例（P9）:「新しいフライトやホテルの予約確認メールが届いたら、その詳細を『My Bali Trip Itinerary』という Google Sheet に自動で追加して。」／「毎月 1 日に、先月の Gmail 内のデジタル請求書を監査して。サブスクリプションの値上げや、間もなく終了するトライアルがあれば通知し、解約メールの下書きを事前に作成して。」
  → 言える:「条件を決めておくと、パソコンを閉じていても動く」（申し送りどおり。「先回り」とは言わない）
- **今の公式ヘルプ（https://support.google.com/gemini/answer/17094507 、英語版で確認）:** "Where did Spark go? I can't find it. Since May, we've been testing Spark in beta with our subscribers. … so we renamed it Task to make it easier to understand."
- **日本は無料で使える:** "Available without a Google AI subscription in Australia, Canada, India, Japan, South Korea, and the US."（日本語版:「オーストラリア、カナダ、インド、日本、韓国、米国では、Google AI サブスクリプションなしでご利用いただけます。」）
- 条件: 日本語版「Gemini モバイルアプリに個人の Google アカウントでログインしていること。現時点では、この機能を仕事用または学校用の Google アカウントで利用することはできません。」
- 承認: "Gemini is designed to always ask for your review and confirmation before it completes certain actions, such as: Sending communications, deleting your data, sharing sensitive info, making purchases, completing financial transactions, and filling out and submitting web forms."
- 利用量: "These usage limits increase with higher Google AI subscriptions."
- T1 の比べっこには入っていない（記事・画面とも4つは Dot・Grok・Muse・Claude）
→ 台詞で言える:「Google の秘書AIは、7月に有料の人向けに日本で始まって、今は名前が『タスク』に変わり、日本では無料でも使える。ただ、さっきの比べっこには入っていない」

### 5-5. Grok Bot（A は公式ページの範囲だけ）
- 公式ページ https://x.ai/bot :「Meet Grok Bot / AI teammates you can give real work to. Bots sign in to your tools, work with your entire team, and come back with finished work.」／ "Bots work right in Slack like any teammate."／ "They work in parallel, hand off to each other, and keep going 24/7."
- 提供元: ページ下部 "© 2026 SpaceX Super Intelligence LLC"（Grok を作っている xAI の会社。T4 は "SpaceXSI" と表記）。利用規約は Cursor（Anysphere）のサイトに日本語版がある（https://cursor.com/ja/terms/grok-bot/2026-10-12）
- 料金: "Premium $30/ month"／"Super $100/ month"／"Ultra $200/ month"
- 承認: "They take projects from start to end, learn how your team works, and check in when your approval is needed."
- **日本で使えるか: 公式に国・地域の記載を見つけられなかった。** 日本語の利用規約は公開されているが、提供国の記載ではない。→ **台詞で「日本で使える」と言わない。** 言うなら「4つのうち Grok Bot は、日本で使えるかは確かめられなかった」
- → 耳で分かる一言:「X（旧ツイッター）の Grok の会社が出している、仕事仲間として働く秘書AI。月30ドルから」

---

## 6. next_step（無料の一歩）の候補

1. **（推奨）無料の Muse か Gemini タスクに、毎週ある用事を一つだけ頼んでみる。** 例:「毎月1日に、先月のメールの請求書を見て、値上げや終わりそうな無料体験を知らせて」（Google 公式ブログの例文そのもの）
   裏づけ: Muse「Museは使用制限付きで無料で利用できます。」（Meta ヘルプ）、Gemini タスク「Available without a Google AI subscription in … Japan」（Google ヘルプ）。T1 の筆者の勧め "test agents on your own recurring jobs, check access before judging, and compare the finished artifacts."
   注意: Gemini タスクは個人の Google アカウントのみ。送信・購入は承認を求める設計だが、請求書のメールを読ませることになるので「何を読ませるかは自分で決める」と一言添える（J1 の工夫）。
2. 同じ頼み方で、無料の2つに同じ用事を頼んで、出来を見比べる（T1 の方法の縮小版、有料契約なし）。
   注意: 「何台も契約しよう」に聞こえないよう、無料の範囲で、と明言する。

---

## 7. 資料カードとグラフに向く箇所

**資料カード（引用は原文、要約なら「要約」と明記）:**
- C1（T1 記事の題）: "Nine Tasks, Four Agents, No Universal Winner" — 驚きの根拠
- C2（T1）: "So this was a practical comparison of my setups, not a controlled model evaluation." — 条件の開示（沙織の論点）
- C3（T1）: "Duet was also slow and asked for permission four times, compared with once for each of the others."
- C4（T2 の題）: "Claude Duet is beautiful. I still forgot to use it"
- C5（T4 Makelky）: "In the subsidized era, use the one you're already in." — 決め手は契約
- C6（J1 日本の50代）:「それぞれのAIには特徴があるので、目的に合わせて使い分けていきたいと思います。」
- C7（Anthropic 公式）: "personal errands, such as booking tickets, aren’t quite as strong" — 各社自身が得意を分けている
- C8（Google ヘルプ）: "Available without a Google AI subscription in … Japan" — 無料の一歩

**グラフ（資料にある数字だけ）:**
- G1（推奨）: **「9つの用事で、一番になった回数」** Grok 3／Muse 3／Dot 1.5／Duet 0.5＋おまけ1（動画の最終画面の "task wins" の表記と、各カードの勝者から。同点の 03 を 0.5 ずつ）。縦棒。
  注意書き案:「一人が自分の環境で試した比べっこ（2026年10月、Claire Vo 氏・How I AI）。つないだアプリがAIごとに違い、Muse は Slack・GitHub 未接続の2つに不参加。筆者は自社製品を持ち、課題の1つはその宣伝動画。」
- G2: 「許可を求めた回数」Dot 1／Grok 1／Muse 1／Duet 4（画面と記事が一致）。number か bar。
- **% のグラフ（93・89・88・79）は勧めない。** 筆者が "not portable performance statistics" と書き、Muse は分母が違う（107/120 と他 /160）。出すなら画面の値どおりにし、注意書きに「点の付け方の式は決めていないと本人が書いている」「Muse は参加しなかった2課題を除いた点」を加える。

---

## 8. 実物写真の当たり（kl_photo_commons.py search）

| 検索語 | 結果 |
|---|---|
| Meta Muse | 彫刻・石棺（ギリシャ神話のムーサ）だけ。製品の写真なし |
| ChatGPT app | ドイツ語の画面キャプチャ（PD/CC0、2024年、AI 出力の制限あり）。dots の写真なし |
| Claude AI app | 熊の写真（無関係） |
| Gemini app | 2024年の Gemini 画面（PD）。Gemini タスクの画面ではない |
| Grok app | 熊の写真（無関係） |
| person using smartphone | 一般のスマホ利用の写真あり（CC0／CC BY-SA。人物が写るものは制作者の確認が要る） |

→ **製品の実物写真は Commons に無い。** 公式の配布素材（Meta ニュースルームの画像・P2 のキャンペーン動画）の利用条件は**確認していない**。使うなら `kl_photo_commons.py import` の前に各社のプレス素材の条件を確かめること。アプリ中心の回なので、資料カードとグラフ中心で足りる見込み。

---

## 開けなかった・確かめられなかったもの
- T1 動画: 08:20 と 30:25 前後以外の場面は目視していない（課題ごとの小さい点数は確認していない）
- T2 の書き起こし（Transcript）と動画 HYb5w4PfPZM の中身
- OpenAI の料金ページ本文（Pro 月100ドルは T3・T4 の記載）
- Grok Bot の提供国
- Muse の日本円の公式料金
- Muse とマネーフォワード ME の連携開始の公式発表（J1 の本人報告のみ）
- issoh.co.jp の Gemini 解説（403）
- 報道（Reuters・Axios・Impress 等）は根拠にしないため、開いて確かめていない

## 問いを変えなくてよい理由
驚き「全部に勝つAIは無い」は記事の題と動画の画面で支えられ、日本の体験者の「目的に合わせて使い分けたい」、米国の2人の「すでに払っているものを使え」、Makelky の「いずれアプリ一つにまとまる」で、問いの両側（一つ／頼み分け）に資料がある。変えるべき点は問いではなく、(1) Gemini を「有料向け」と言わないこと、(2) 日本の YouTube の比べっことの差を「使い続けた人が何を残したか」と「決め手は契約」に置くこと、の2つ。
