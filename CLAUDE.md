# CLAUDE.md

Claude Code 用のメモ: 何が壊れるかと、装置の build・flash・読み取りの仕方。使い方は [README.md](README.md)
にある。文書は、Claude への指示であるこのファイルを除いて英語だけで書く。fleet の
[doc-consistency policy](https://github.com/akira-toriyama/.github/blob/main/docs/doc-consistency-policy.md) に
従う。

## この repo は何か

- **Cyboard Imprint**（board `assimilator-bt`、shield `imprint_left` / `imprint_right`、どちらも Cyboard の
  `zmk-keyboards` のもの）と、その split central である **Imprint Dongle**（ZMK の `xiao_ble/nrf52840/zmk`、
  Cyboard の shield `imprint_dongle`）の ZMK user-config。repo の root に置いてある。
- 対になる **Prospector Dongle**（`xiao_ble/nrf52840/zmk`、own module の
  [zmk-vfx-beacon](https://github.com/akira-toriyama/zmk-vfx-beacon) の shield `prospector`。
  文書はそちらにある）は、Imprint Dongle の status advertisement から、左右の half の電池を sprite の下に
  表示する（advertisement が modifier の押下を伝えている間、sprite は後ろ姿になる）。そのために passive に scan
  する。zmk-vfx-beacon の sprite receiver（`CONFIG_BEACON_SPRITE_RECEIVE`、shield の既定）が入ってからは、
  `Prospector Dongle` の名前で、接続できる広告も出す。sprite sender が、sprite pack を sprite room に
  書き込めるようにするためである（2026-10-12。実機では 2026-10-13 から毎日）。sprite sender は zmk-vfx-beacon の
  `tools/sprite-sender` で、dotfiles の LaunchAgent が 1 日 1 回動かす。その設定と状態は、ユーザーの private の
  設定の repo にある（glossary）。Prospector Dongle は、pairing を決してしない（`CONFIG_ZMK_BLE=n`）。USB では、
  product が `Prospector Dongle` の CDC ACM port 1 つになり、HID は無い（2026-09-26）。画面は、キーを押さないまま
  5 分たつと消える（`CONFIG_BEACON_SCREEN_OFF_AFTER_S`、既定は 300。2026-10-04 に 20 秒の設定で見た）。
- [chord](https://github.com/akira-toriyama/chord)（別の repo）は macOS の host bridge で、Imprint Dongle の
  vendor HID report を読む（`&vkey` は 0x20、split battery は 0x21）。
- 依存を少なくする: Python は stdlib だけを使い、macOS の `/usr/bin/python3` で動かす（3.9 なので、`match` も
  `X | Y` の union も使えない）。ほかは shell で、Node や重い toolchain は使わない。task は、
  [akira-toriyama/projects](https://github.com/akira-toriyama/projects) の furrow board にある。
- [docs/glossary.md](docs/glossary.md) には必ず従う: 正式な名前だけを使い、`Don't call it:` の同義語は決して
  使わない。新しい用語や改名した用語は、code と同じ PR に入れる（装置の名前は Cyboard Imprint、Imprint Dongle、
  Prospector Dongle。「XIAO」や「Canon Dongle」とは決して呼ばない）。

## どこを見るか

- `config/`: `imprint.keymap`、`west.yml`、生成される `vkey-aliases.toml`、`imprint.json`（keymap-drawer の物理
  layout）、shield ごとの conf と overlay。keymap は `behavior_macros.h` と、keymap 側の `*.dtsi` を include
  する。左右の half の overlay は `lantern_rail.dtsi`、`cdc_acm_port.dtsi`、`lantern_keys.dtsi` を include
  する。ZMK は、shield 名の prefix に当たる `.conf` をすべて merge する（`imprint.conf` は imprint の 3 つの
  target すべてに効く）が、overlay は最初に当たった 1 つだけを取る。`config/imprint.overlay` を置くと、
  `imprint_left.overlay` が黙って置き換わる（`app/boards/post_boards_shields.cmake`）。[build.yaml](build.yaml):
  build target の一覧はここだけにある。`patches/zmk/`、`patches/zephyr/`: どの build の前にも当てる。理由と PR
  は、それぞれの README にある。
- `scripts/`: flag と契約は、それぞれの header に書いてある。`flash-impl.sh` は、`flash-watch.sh` /
  `flash-reset.sh` の本体。`dongle.py` は引数を解析し、各コマンドの code は、その横のファイルにある（一覧はその
  header）。ほかの script の使いどころは、下の「ビルド」「デバッグと装置の操作」「不変条件」の節にある。test
  （`test_*.py`）に装置は要らない: `python3 -m unittest discover -s scripts`（CI は `tools-test.yml` で、macOS
  の `/usr/bin/python3` と Ubuntu で動かす）。
- `tests/keymap/`: keymap test（下の「ビルド」）。
- [docs/recovery.md](docs/recovery.md): pairing の復旧と、新しい個体の立ち上げ。
  [assets/README.md](assets/README.md): sprite のファイル。
  `keymap_drawer.config.yaml` は keymap-drawer の設定で、出力は `keymap-drawer/`。

## ビルド

- `./scripts/build-zmk.sh [all | imprint | <shield> | <board>:<shield>]... [flags]`（Docker。target を省くと
  all、`imprint` は build.yaml の `imprint*` の shield）。flag（その header にある）: `--update`（west update
  をする。付けなければ、zmk@main と各 branch は cache の commit のまま）、`--clean`、`--reset`
  （`CONFIG_ZMK_SETTINGS_RESET_ON_START=y`: 起動のたびに設定と bond を消す）、`--logging`、
  `--kconfig CONFIG_X=V`、`--tag <name>`、`--module <dir>`（own module の手元の tree を、その pin の代わりに
  使う。まだ pin していない own module の tree でもよい。繰り返せる）、`--sprite`、`--sender-config`。
- この Mac の手元の build は、1 度に 1 つ: `build-zmk.sh` と、両方の module の `build.sh` は、どの checkout と
  `ZMK_WS` でも、`~/.cache/zmk-docker-build.lock` で順番を取る。ほかの build を見つけた run は、それを stderr に
  示し（`waiting for the build of <checkout> (pid …, since …)`）、待ち、それから入力を読み直して build する。
  そのため、先に `docker ps` を打たなくてよい。ほかの方法で始めた container は、順番を取らない。workspace には、
  別の lock `$ZMK_WS/.lock` がある。`--clean` か `stamp.py` がそれを持っている間は、build は止まる（exit 1）。
  `stamp.py digest` と `dongle.py check` がその lock を待つのは、clone に無い pin を fetch するときだけ。
- image: `firmware/<shield>[-sprite][-logging][-kconfig][-<module>…][_RESET][-<tag>].uf2`（`-<module>` は、
  名前から `zmk-vfx-` か `zmk-` を除いたもの: `-beacon`、`-lantern`、名前の順）。何も付かない `<shield>.uf2` /
  `<shield>_RESET.uf2`（flash-watch.sh、flash-reset.sh、`flash-dongle.sh <device>` が使うもの）は、必ず pin
  どおりの build になる。west の topdir は `~/.cache/zmk-canon/cfgrepo`（毎回の run が、`config/`、`patches/`、
  `scripts/`、`build.yaml` をそこに同期する）。image ごとに、`build/<image name>/` に `build.log`（終わりに
  FLASH/RAM）と `zephyr/{.config,zephyr.dts,zmk.map,zmk.elf}` が残る（elf は、macOS の `nm -S -n` と
  `objdump -d --disassemble-symbols=<function>` で読める。container は要らない）。
- どの image も firmware stamp（「不変条件」）を持つ。`zmk-west.sh build` は、`CONFIG_USB_DEVICE_MANUFACTURER`
  を `scripts/stamp.py stamp` の値にし、build の後に `stamp.py verify` を動かす。verify は、build が読んだ
  `config/` のファイルと stamp の表が違うとき、または `.config` に stamp が無いときに、run を失敗させる（Zephyr
  は、効かなかった値に warning を出すだけ）。verify の行
  `=== STAMP <image>: ZMK Project (canon <shield> <12 hex><variant>) (N config files, M patches)` が、
  `build.log` の最後になる。`python3 scripts/stamp.py digest <shield> [--ref origin/main] [--files]` は、digest
  と表を手で出す。
- own module の cache の clone（`modules/zmk-vfx-beacon`、`modules/zmk-vfx-lantern`。
  `python3 scripts/stamp.py pins` が挙げる project）を、決して編集しない。どの build も、それぞれを pin に
  checkout し（`--module` が置き換えるものも同じ。stamp は、pin の tree id を clone から取る）、手元の
  変更があれば止まる。そのため、pin bump に `--update` は要らない。`--module` の image が装置に残るのは、次に
  pin どおりの image を flash するまでで、merge の後には、どのセッションもそれを行う。module を merge したら、
  同じ機会にここの pin を上げる（2026-10-26: #278 のセッションが、zmk-vfx-beacon#45 の worktree の build の
  上に、main の `prospector.uf2` を flash した。pin はまだその merge より前を指していて、pin bump まで、画面は
  sprite room にあるものを描けなかった）。`zmk-west.sh update` は、先に patch を外す（west は、patch の当たった
  ファイルを動かすことを拒む）。`patch` は、当たっているものを飛ばし、合わなくなったもので失敗する。patch の
  ファイルを変えたら、cache の tree を 1 度リセットする必要がある
  （[patches/zmk/README.md](patches/zmk/README.md)）。途中で切れた update は、次の build でもう
  一度動く（`cfgrepo/.west-update-started`）。patch を足す・変える・外す作業は、専用の workspace で build する
  （`ZMK_WS=<dir>`。`cfgrepo` を、`build/` を除いて `cp -Rc` で写す）。共有の tree に当てた patch は、それを
  持たない checkout の次の build にも残る。
- CI: `build.yml`（PR、手動、zmk@main の破損を見つける月曜の回）と `release.yml`（main への push のたび。main の
  build はこれだけ）は、この repo の reusable `zmk-build.yml` を呼ぶ。ZMK の `build-user-config.yml` は
  呼ばない。patch を当てず（`&vkey` が解決されない）、SHA の指定でしか動かせない（fleet の zizmor の policy）
  からである。job id `build` と job の名前を変えない。必須の check `build / Build (<board>, <shield>)` の
  名前になる。build が読むファイルを 1 つも変えない main への PR では、これらの job は step を飛ばして通る。どの
  build も読まないファイルの一覧は、`scripts/build-scope.sh` にある（その header。表の test は
  `tests/build-scope.test.sh`）。一覧に無いファイルが変われば build する。release: version を動かす main への
  push は、更新され続ける draft を作るか書き換え（`release.yml`）、`ASSETS` の許可リストの image を付ける。tag
  は、手で publish したときに付く。新しい build.yaml の target は `ASSETS` に加える。加えなければ、draft の job
  が失敗する。PR では、build の job は base の image も build して比べる。summary と log は、image ごとに、
  同一か、firmware stamp を除いて同一か、FLASH と RAM がどれだけ動いたかを示す。コメントや refactoring が image
  を変えないことは、手元で 2 回 build する代わりに、これで確かめる。build が新しく呼ぶようになった script、
  workflow、action は、同じ PR で `unread()` の一覧から外す。
- keymap test（`keymap-test.yml`、`tests/keymap/`）: ZMK の `native_sim` で build した `config/imprint.keymap`
  に、`native_sim.keymap` に並べた押下を流し、`events.patterns` が拾う log の行を `keycode_events.snapshot` と
  比べる。動くのは、`config/`、`patches/`、`tests/keymap/`、`scripts/zmk-west.sh`、この workflow のどれかが
  変わったときと、毎週。このように絞ってあるので、必須の check ではない。keymap を意図して変えた後は、赤い run
  の artifact `keymap-test-logs` から `keycode_events.log` を取り、diff が意図した変更どおりに読めたら、新しい
  snapshot にする。pin bump や ZMK の更新の後の赤い run は、振る舞いの変化か、ZMK の debug log の文言の
  変化のどちらかで、どちらかは diff で分かる。この test は、trackball、LED、split と BLE、USB report の中身を
  見ない（vkey の隠れた Ctrl と Alt は、`mask mods` としてだけ現れる）。Mac の Docker で動かすことは未検証。

## デバッグと装置の操作（Debugging）

| 目的 | コマンド | 正常な結果 |
| --- | --- | --- |
| image を作る | `./scripts/build-zmk.sh <targets> [--logging]` | `images:` の行 `firmware/<name>.uf2  <12 hex>  FLASH … RAM …`、続いて `revisions: zmk …, zmk-keyboards …, zmk-vfx-beacon <hash> (pin), zmk-vfx-lantern <hash> (pin)`（`--module` の tree は `<dir> @ <describe> (--module)`） |
| USB につないだどれか 1 つの装置を、double-tap なしで flash する | `./scripts/flash-dongle.sh <prospector \| imprint_dongle \| imprint_left \| imprint_right \| image.uf2>`（`--dry-run` は確認だけ、`--wait N` は KVM switch が隠した dongle を待つ、`--reset` は `*_RESET*` 用。half は、data ケーブルで USB から給電している間だけ flash できる。左右とも挿したままでよい） | 最後の行が `[HH:MM:SS] DONE <device> serial=… <image> sha256=<the build summary's 12 hex>` で、exit 0。その後に、画面が出るか、左右の half で打てるか、flash した half で打てて光る（再列挙しただけでは、どの image が起動したかは分からない）。`TIMES` は、各項目を 1200 baud の touch から数える。Imprint Dongle の各段階は、mount が 2.2-2.6 秒、copy が 9.5-12.2 秒、再列挙が 0.7-1.3 秒（2026-09-27、t-eray、#222）。half は、mount が 2.6-2.9 秒、ボリュームが消えるのが 4.0-4.3 秒（変わっていない image）、port と一緒に戻るのが 5.0-5.3 秒（2026-10-19、t-y6dz、half ごとに 2 回） |
| half と Imprint Dongle を double-tap で flash する（1200 baud の入口を持つ最初の image、`_RESET` の手順、失敗した run） | `./scripts/flash-watch.sh` か `./scripts/flash-reset.sh`（`--yes` で確認を飛ばす）を動かし、装置を 1 つずつ double-tap する。左の half を右より先にする（mount の順で左右が決まる）。reset の build の後は、[docs/recovery.md](docs/recovery.md) の B の順（source から読んだもので、実機ではまだ動かしていない） | `[HH:MM:SS] ALL DONE: left + right + dongle`（flash-reset.sh では ` (NVS wiped)` が付く）、exit 0 |
| canon の装置を探す | `python3 scripts/dongle.py list` | 4 つの target のそれぞれに、`/dev/cu.*` の port、`location=… serial=…`、`port free`（half は stamp で見分ける。右の half の product string は空）。`/Volumes/XIAO-SENSE  not mounted`、`flashers  none running` |
| USB の firmware は、origin/main が build するものか | `python3 scripts/dongle.py check [--json]`（`git fetch` の後に。port は開かない） | 装置と、つながっていない target ごとに 1 行: `imprint_dongle  current  stamp=<12 hex>  main=<12 hex>  serial=…  product="Imprint Dongle"`。exit code は、すべての装置が `current` なら 0（つながっていない target は問題にしない）、`behind`（`since=<commits>`）、`off-main`、`debug`（`inputs=current\|behind\|off-main`）、`unstamped` なら 1、digest を計算できなければ 3 |
| Prospector Dongle の画面を、消えていても点いていても見る | `python3 scripts/dongle.py shot --out <scratch>/shot.png`（git の work tree の中には決して書かない。log reader が port を持っている間は断る）を動かし、その PNG を Read で開く | stdout に PNG の path、stderr に `dongle.py shot: 280x240 in N bands, CRC-32 ok, …` |
| half の effect を選ぶ、または聞く（pick） | `python3 scripts/dongle.py effect [--wait N] [<name> …] [RRGGBB]`（`thin-ring`、`disc`、`stain`、`cross-ring`、`beams`、`water`、`dart`、`heatmap`、`pinwheel`、`bars`、`layer-keys` から 1 つ以上、その後に色を 1 つまで。何も付けなければ聞く。これらの代わりに `--daily` を付けると、その日の effect になる。押下の effect から thin ring を除いた 9 つを上の順に並べ、その土地の日付の序数を 9 で割った余りで選び、色は付けない。断る条件と `--wait` は下の palette と同じ） | 選んだときは、stdout に `effect ok` と名前、色を付けたならその色（`--daily` は、先に stderr に `the effect of <date> is <name> (day <ordinal>, <i> of the 9 in the round)` と出す）。聞いたときは、`effect <names> [RRGGBB]` か `effect none`（Mac が初めて選ぶまでは `none` で、その間 half は crossing ring を描く）。どちらも exit 0。点いている half の次のキーで、選んだ effect が描かれる（`layer-keys` では、押さえている Number、Symbol 1、Symbol 2、Function の layer が自分のキーを光らせ、そのキーはすべて右の half にある。押さえている Vkey layer は、half ごとに 15 個を光らせる。arrow layer と、キーだけの押下では、何も光らない）。色を設定している間は、どの effect もその 1 色で描き（stain の染めも）、設定が無ければ palette の色で描く。logging の image では、half に `effect: <mask> rrggbb stored`、dongle に `effect: pick <mask> rrggbb from …` と `effect: resent to half N` が出る（`<mask>` は pick の bit を hex 8 桁で書いたもので、`layer-keys` なら `00000100`。色が無ければ `rrggbb` は `000000`） |
| half の intro（boot light に流れるもの）を選ぶ、または聞く | `python3 scripts/dongle.py intro [--wait N] [<name>]`（`bands` か `star-waves` のどちらか 1 つ。何も付けなければ聞く。断る条件と `--wait` は下の palette と同じ） | 選んだときは、stdout に `intro ok` と名前。聞いたときは、`intro <name>` か `intro none`（Mac が初めて選ぶまでは `none` で、その間 half は star waves を流す）。どちらも exit 0。half の次の boot light（ケーブルを挿したとき、または起動）で、選んだ intro が流れる。bands は 1 秒、star waves は 10 秒。logging の image では、half に `intro: 0000000X stored`、dongle に `intro: pick 0000000X from …` と `intro: resent to half N` が出る |
| tempo（速く打つほど effect が速くなる）を選ぶ、または聞く | `python3 scripts/dongle.py tempo [--wait N] [on \| off]`（何も付けなければ聞く。断る条件と `--wait` は下の palette と同じ） | 選んだときは、stdout に `tempo ok on` か `tempo ok off`。聞いたときは、`tempo on` か `tempo off` か `tempo none`（Mac が初めて選ぶまでは `none` で、その間 half では tempo が働く）。どちらも exit 0。on なら、次の thin ring、disc、stain の輪、crossing ring、beams、dart、pinwheel は、ユーザーが 1 秒に 8 回打っている間、最大 2 倍の速さで進む。logging の image では、half に `tempo: 0000000X stored`、dongle に `tempo: pick 0000000X from …` と `tempo: resent to half N` が出る |
| half の LED の色（palette）を設定する、または聞く | `python3 scripts/dongle.py palette [--wait N] [RRGGBB …]`（1 色から 6 色を、slot 0 から順に入れる。何も付けなければ聞く。log reader が port を持っている間は断る。USB に Imprint Dongle が無ければ exit 1 で、再試行はしない。`--wait N` を付けると、先に dongle を 0.5 秒ごとに探し、`not ready` と答える間は聞き直す。KVM switch は dongle を隠し、再起動させていることもある） | 設定したときは、stdout に `palette ok` と 6 つの `RRGGBB`。聞いたときは、`palette RRGGBB …` か `palette none`（slot が 4 つから 6 つになった変更をまたいで flash した装置も、次に設定するまで `none`）。どちらも exit 0。`--wait` を付けると、stderr にも `dongle.py: waited N s for the "Imprint Dongle"` と出て、再起動した dongle が設定を読み込んでいる間は `palette error: not ready …; asking again` と出る。点いている half の次の effect が、新しい色になる。logging の image では、half に `slots 0-1 … stored`、dongle に `N colour(s) from …` と `resent to half N` が出る |

- **`ERROR … no bootloader volume` か `went away before the copy` が 1 度出たら止まる。ほかの keyboard の装置を
  試さない**。flash-dongle.sh は、これを latch で守らせる（`~/.cache/zmk-canon/flash-dongle.latch`。その header
  に、latch を掛けるほかの run も挙げてある: 止まったままの copy、mount されたままのボリューム）。そうした run
  の後は、`DONE` で終わる run があるか、Mac を再起動するまで、`--dry-run` も含めて Imprint Dongle と half を
  断る（Prospector Dongle は keyboard ではないので、先に試す装置になる）。装置は bootloader に入ったままになり、
  挿し直すまで何も打てない（Imprint Dongle なら keyboard 全体が打てなくなり、ユーザーは指示を
  打つこともできない）。2026-10-19 には、6 回の run が続けてこの形で失敗した（Imprint Dongle と左の half が
  2 回ずつ、Prospector Dongle が 2 回。2 つのセッション）。その前に、LG のモニターのハブ（USB の location は
  `0x0211x000`。dongle 2 つと half がつながっていた）が、3 回再列挙していた（18:25-19:04、KVM switch か）。
  同じ日のそれより前には、同じハブを通した 6 回の run が成功していた。
  `/usr/bin/log show --info --debug --predicate 'sender == "IOUSBMassStorageDriver"'`（zsh の builtin の `log`
  は何も出さない）では、bootloader の最初の WRITE が、bulk OUT endpoint 0x03 で `0xe00002ed`（応答なし）
  となって、約 0.4 秒おきに 5 回失敗していた。macOS はそのたびに装置をリセットし、最後に driver を終わらせ、
  bootloader は driver なしで再列挙した。READ と CDC port は動き続けた。Chrome の user client は原因ではなかった
  （その open は、成功する run の間も同じ形で失敗する）。Mac の再起動で直った（23:32。Prospector Dongle は、
  23:36 に log に WRITE の timeout なしで成功し、続いて Imprint Dongle も、同じハブを通して成功した）。**この
  状態が起きたのは、2027-01-02 まで canon の装置がすべて 12 Mbps でつながっていた 4 port のハブ（モニターのハブの
  下流。`0x1a40/0101`、single-TT のハブ、`bDeviceProtocol` 1。2026-10-21 までは `0x02110000`、それからは
  `0x02120000`、t-skdt）のところである。ハブの中か、Mac のハブの扱いかは、測っていない。そのハブをモニターから抜いて
  挿し直すと、1 度は直った。Mac の再起動は、試した 4 回とも効いた（2026-10-19、10-20、10-21、t-skdt。
  2026-11-16、t-xe2q）**（2026-10-20、t-v31c）。ほかにも 3 回の run が、09:26-09:49 に port 4 で同じ形で
  失敗していた。モニターのハブが 09:12-09:16 に再接続した後だった。前の晩の失敗は port 1 と 3 で、どちらもほかの
  時刻には成功していた。同じ装置、ケーブル、port、image が、23:08 に失敗し、23:36 に成功していた。ホストによる
  ハブの再列挙（bus reset で、ハブの電源は入ったまま）と、装置の挿し直しでは直らなかった。10:27 に電源を
  26 秒切ると直った（Prospector Dongle が、port 4 で 10:29 と 10:31 に `DONE`。書き込みについて log に出たのは、
  再起動のときの正常な `0xe0005000 (pipe stalled)` だけ）。その日の午後は、電源を切っても直らなかった
  （t-gsm2）。14:52-14:58 に run が失敗した後、ハブの電源を約 11 秒、続いて約 20 秒切ったが、Prospector Dongle
  はどちらの後も同じ形で失敗し、Mac の再起動で直った（15:07 に `DONE`）。2026-10-21 も直らなかった。ハブは、
  モニターのハブの別の port に戻り（`0x0212xxxx`。記録からは、長さの分からない挿し直しと推測される）、再起動の
  前に Prospector Dongle がまた失敗した（t-skdt）。ハブの電源をもっと長く切ればよいのか、何がハブをこの
  状態にするのかは、分かっていない。2026-10-20 の朝までは、モニターのハブの再接続（KVM switch）4 回のうち 3 回の
  後に、この状態になっていた（t-v31c）。その日の午後は、14:42 に run が成功した後、切り替えなしでこの
  状態になった（t-gsm2）。2026-10-21 は、3 回の再接続のどの後にも run が成功した（t-skdt）。2026-11-16 には、
  Prospector Dongle の run が 2 回失敗した。15:05 は、copy の前にボリュームが消えた。15:10 は、copy を始めて
  3 秒で消え、30 秒以内に port が戻らず、log には 5 回のリセットと driver の終了があった。その間にハブを
  挿し直したかは、記録に無い。再起動の後は、dongle を 2 つとも flash できた（15:36、15:38。t-xe2q）。復旧:
  取り残された装置を挿し直し、装置がつながるハブ（`0x02120000`）をモニターの側で 30 秒以上抜いてから挿し直し、
  Prospector Dongle の run を 1 回行う。同じ形で失敗したら、Mac を再起動し、もう一度 Prospector Dongle の run を
  行う。その後に、keyboard の装置を flash する。装置は、モニターの下流のハブにつないだままにする（外付けドライブは
  Mac 本体の port につなぐ）。
- **日常で使う装置 4 台は、モニターの下流にある `0x2109/0x2822` のハブ（`bDeviceProtocol` 2）につながる**
  （2027-01-02 から、t-gdn2）。`0x02120000` のハブに右の half と Prospector Dongle が、その port 4 にある同じ型の
  ハブ（`0x02124000`）に左の half と Imprint Dongle がつながる。どれも 12 Mbps。同じ日に、挿し替えなしで 4 台を 1 回
  ずつ続けて flash し、どれも `DONE` で終わった。上の失敗は、このハブではまだ起きていない。起きたときに、ハブを
  抜いて挿し直せば直るかは、測っていない。
- **test では、sprite sender の `daily` を `--dry-run` なしで動かさず、`send` も決して動かさない**: この Mac の
  build は、scratch の写しでの素の `swift build` も含めて、BLE で本物の Prospector Dongle に届く。sprite room
  は、上書きしたものの写しを持たない。挿し直しても flash しても、元に戻らない（2026-11-05、e-ehzy: review の
  script が 4 回上書きした。どれも、自分の run は送信の前に止まると思っていた）。agent への指示には、これを
  言葉で書く。`--dry-run` の先の処理を見るには、写しの中で `Sender` を stub にし、stub が効いたことを確かめる。
  `report` は読むだけ。
- 変わっていない image の copy は、24 秒ではなく約 3 秒で終わる（Prospector Dongle、bootloader 0.6.1、
  2026-09-26）。同じ page は飛ばし（`src/flash_nrf5x.c`）、すべての block が届いて初めて終わる
  （`src/usb/msc_uf2.c`）ので、途中で切れた copy ではない。
- `python3 scripts/dongle.py log prospector imprint_dongle --seconds N [--grep RE] [--out FILE]`: 行は
  `MM-DD HH:MM:SS.mmm <device>`、縦棒、本文の順。期限で exit 0、装置が 1 度も現れなければ 1。115200 だけ。dongle
  の再起動をまたいで追う（起動時の log を取るなら、flash の前に始める）。`--raw` が無ければ、キーの event の行を
  捨てる。ZMK がそこに log を出すのは、`--logging` の image だけ（4 KiB の CDC の ring が起動時の log を保つ。
  ZMK は INFO）。定期的に出る行は、zmk-vfx-beacon の CLAUDE.md が説明している。log の出力を repo に決して
  書かず、`--raw` の行をどこにも貼らない。打鍵が入っているからである。
- split の電池と接続の行は、ZMK の DEBUG で出る:
  `imprint_dongle --logging --kconfig CONFIG_ZMK_LOGGING_MINIMAL=n` を build し、
  `firmware/imprint_dongle-logging-kconfig.uf2` を flash し、`--grep '(?i)battery level|connected'` で読む。
  DEBUG は起動時の log をあふれさせ、keycode も log に出す。接続を見るには、half の電源を入れ直す。終わったら、
  製品の image を flash し直す。素の `--logging` の image では、残量は zmk-vfx-beacon の 1 分ごとの行にだけ
  出る（`--grep 'battery [0-9]+/[0-9]+'`）。

## 不変条件（Invariants）

- **west の manifest は [config/west.yml](config/west.yml) で、topdir は repo の root になる**。そのため、repo
  の中で `west init` / `west update` を決して動かさない。work tree に、zmk、zephyr、すべての module の clone が
  入ってしまう（build-zmk.sh は、workspace の写しで build する）。ZMK のほかに 3 つの module を挙げている
  （zmk-keyboards の manifest の import が、`zmk-pmw3610-driver` を加える）:
  - **Cyboard の `zmk-keyboards` は branch `zephyr-4.1` を使い、`main` は決して使わない**: `main` は
    2026-07-07 から ZMK を `v0.3.0` に pin し、HWv1 の `assimilator-bt`（`boards/arm/`）を持つ。それを zmk@main
    と組み合わせると、assimilator-bt の 2 つの target が `Kconfig/soc/Kconfig.defconfig not found` で失敗する
    （一部だけ赤くなる。CI での最初は 2026-07-11 で、そのころ canon の中にあった `imprint_dongle` の shield は
    緑のままだった）。HWv2 の board は `zephyr-4.1` にあり、Cyboard 自身の west.yml もそう書いている。
    2026-07-30 に、このままにすると決めた（t-wz4k）。
  - **own module の `zmk-vfx-beacon` は、commit の SHA で pin する**。zmk-vfx-beacon の release を待たずに、
    canon が変更を取り込めるようにするためである（2026-09-26、t-5gxp）。`prospector` の shield と、Imprint
    Dongle の status broadcaster（payload は、その `src/status_payload.h`）を持つ。そちらの merge の後に、手で
    SHA を上げる。
  - **own module の `zmk-vfx-lantern` も、同じように commit の SHA で pin する**（2026-10-19、t-26y4）。
    受け持つのは、half のキーの LED（USB が half に給電し、half が使われている間だけ点く）と、boot light。LED
    rail もこの module のもの（下の不変条件）。そちらの merge の後に、手で SHA を上げる。
    - LED が見せるものは、ユーザーが実機で選んだもの（t-skdt、t-5v1f、t-6ttk、t-5hqx。行と理由は
      `config/imprint_left.conf` にあり、`imprint_right.conf` は同じ行を持つ）。picture は無く、点灯中もどの
      キーも黒い（`CONFIG_LANTERN_NO_PICTURE`。countdown も一緒に切ってある、`CONFIG_LANTERN_COUNTDOWN=n`）。
      intro は、boot light として、またケーブルを挿すたびに流れる。image には 2 つ入っている（glossary:
      intro）。bands は、palette の bands を 1 秒出す（`CONFIG_LANTERN_INTRO_BANDS`）。star waves は、赤・青・
      緑だけで、白は決して使わず、外側のキーから親指へ行って戻る 10 秒（`CONFIG_LANTERN_INTRO_STAR_WAVES`。
      glossary: star waves）。キーを押した後と、layer を押さえている間は、effect が出る（glossary: effect、thin
      ring、disc、stain、crossing ring、beams、water、dart、heatmap、pinwheel、bars、layer keys）。image には
      11 個入っている（`CONFIG_LANTERN_THIN_RING`、`CONFIG_LANTERN_DISC`、`CONFIG_LANTERN_STAIN`、
      `CONFIG_LANTERN_CROSS_RING`、`CONFIG_LANTERN_BEAMS`、`CONFIG_LANTERN_WATER`、`CONFIG_LANTERN_DART`、
      `CONFIG_LANTERN_HEATMAP`、`CONFIG_LANTERN_PINWHEEL`、`CONFIG_LANTERN_BARS`、
      `CONFIG_LANTERN_LAYER_KEYS`）。pinwheel と bars は、effect の見直し（t-q3e3）で足し、2026-12-27 に
      実機で、ユーザーが見て OK とした。tempo（`CONFIG_LANTERN_TEMPO`。glossary: tempo）も入っている。thin
      ring、disc、stain の輪、crossing ring、beams、dart、pinwheel は、直近 2 秒の押下が 1 秒に 8 回になると、
      最大 2 倍の速さになる。押下は左右の half の分を数え、輪が飛ばないように、速さをなめらかに変える。water、
      heatmap、bars、layer keys は、自分の速さのまま。countdown（glossary）と、ほかの picture（bands、solid、
      gradient、scatter）は、試しの image（`--kconfig`）のために module に残っている。
      `CONFIG_LANTERN_BRIGHTNESS`（module の既定、16 %）は frame の上限を決め、effect
      はその下で最大の明るさで描く。
    - pick は、どの intro を流すか、どの effect を描くか、tempo を働かせるかを決める。仕組みは module に 1 つで
      （`src/pick.c`）、語と behavior はそれぞれに 1 つある。`python3 scripts/dongle.py <word> …` は、Imprint
      Dongle の CDC ACM port に 1 行を渡す（`<word>` だけなら聞く。返事は `<word> ok …`、`<word> …`、
      `<word> none`、`<word> error: …`）。dongle は pick を NVS に保存し（`lantern/<word>/mask`）、
      `config/imprint_behaviors.dtsi` の behavior の node `<word>` を通して、両方の half に転送する（invocation
      は 1 回で、param1 は、その語についての module の bit の mask）。それぞれの half は pick を保存し、自分が
      build しているもののうち、pick が指すものに従う。Mac が初めて選ぶまでと、保存した pick が half の build
      しているものを 1 つも指さないときは、下の既定になる。名前と bit は、module にあるその語の表と、
      `scripts/lantern_line.py` にある、同じ名前を表の順に並べた一覧で決まる。新しい名前は、conf の行と glossary
      の項目と一緒に、1 つの PR で両方に入れる。
      - `effect`（`thin-ring`、`disc`、`stain`、`cross-ring`、`beams`、`water`、`dart`、`heatmap`、`pinwheel`、
        `bars`、`layer-keys`。module の `LANTERN_EFFECT_LIST`、その `src/effect.h` と、`EFFECTS`。表の各行は、
        `src/effects/` の下のファイルで定義した項目で、stain のものは thin ring のファイルにある）: 名前を 1
        つ以上取る。今は 1 度に 1 つ使っていて、2 つ以上なら一緒に描く。その後に、色を 1 つまで取る（t-rgp5）。
        色を付けると、選んだ effect はすべて、stain の染めも含めて、下に書く色の出どころの代わりに、その 1
        色で描く。色なしの pick で元に戻る。返事は、色が設定されていれば最後にその色を出す。NVS の値は mask、
        続いて色を持ち、param2 が色になる（`0xRRGGBB`。0 なら effect 自身の色）。既定は crossing ring で、
        ユーザーの評価が最も高かったもの（`CONFIG_LANTERN_EFFECT_DEFAULT_CROSS_RING`、module の choice
        `LANTERN_EFFECT_DEFAULT`。色は `CONFIG_LANTERN_EFFECT_COLOUR` で、0 のままなら palette の色）。bit 7 と
        9 は、どの effect のものでもない。そのため、`layer-keys` は bit 8、mask `0x100` で、`heatmap` は bit
        10、`0x400`、`pinwheel` は bit 11、`0x800`、`bars` は bit 12、`0x1000` になる。layer keys
        は表の最後の行のままにする。色の実機の記録は 2026-10-27（t-rgp5。3 つとも、zmk-vfx-lantern 3b6c21e を
        pin した image）: `effect stain FF0000` で half が赤く染まり、`effect stain` で palette の色に戻った。
        dongle が保存していた pick は、色より前の image からの flash の後も残った（`effect dart` と、
        前にも後にも答えた。4 byte の mask は、色 0 として読まれた）。
      - `intro`（`bands`、`star-waves`。module の `LANTERN_INTRO_LIST`、その `src/intro.h` と、`INTROS`。
        t-qvgv）: 名前は 1 つで、half の次の boot light（起動か、ケーブルを挿したとき）に流れる。既定は star
        waves（`CONFIG_LANTERN_INTRO_DEFAULT_STAR_WAVES`）。
      - `tempo`（`on` は bit 0、`off` は bit 1。module の `LANTERN_TEMPO_LIST`、その `src/tempo.h` と、
        `TEMPOS`。t-6ttk、2026-11-02）: 状態は 1 つで、half は次の frame から従う。既定では tempo が働く（module
        の `CONFIG_LANTERN_TEMPO_DEFAULT` が `y`）。2026-11-02 に実機で（zmk-vfx-lantern 4d95faf の試しの image
        を両方の half に入れ、dongle は変えず、pick は cross-ring）、ユーザーが見て OK とした。pick は、pin bump
        から実機に入っている。
      - module は、split central の keymap が `&effect <mask> <colour>`、その node `effect_next`（順に次の
        effect へ進む）、`&intro`、`&tempo` を bind することも許す。ホストの無い keyboard のためのもの。canon の
        keymap はどれも bind せず、Mac が選ぶ（t-5hqx）。`config/imprint_behaviors.dtsi` は `effect_next` の
        node を宣言しない（そのため、`CONFIG_LANTERN_EFFECT_NEXT` は dongle の `.config` に入らない）。どれも、
        実機では確かめていない。
    - 色は palette（glossary。t-k9e9。slot は t-0967 から 6 つ）: `python3 scripts/dongle.py palette RRGGBB…`
      が、6 色を同じ形で Imprint Dongle に渡す（`palette` だけなら聞く。返事は `palette ok …`、`palette …`、
      `palette none`、`palette error: …`）。dongle は NVS に保存し（`lantern/palette/colours`）、behavior の
      node `palette` を通して転送する。crossing ring と beams の色は、押したキーの band の色
      （`config/lantern_keys.dtsi` の slot: 0..4 が左から右へ、左右の half にまたがる 5 つの band になる。band
      が見えるのは、ほかには bands の intro だけ）。water は、山が palette の最初の色、谷が最後の色。dart は、
      押したキーで最初の色、そこから board の幅だけ先で最後の色になるように、palette をたどる（どの effect の
      色も、glossary の palette の項目にある）。どの装置も、dongle も、slot の数が違う保存済みの palette
      （t-0967 より前の image のもの）を、読み込むときに無視する。そのため dongle は、Mac がもう一度送るまで
      `palette none` と答える。daily palette（t-0967）: sprite sender が最後に送った sprite の GIF の 5 色で、
      zmk-vfx-beacon の `sprite-sender colours` が出す。dotfiles の LaunchAgent が、差し替えに成功するたびに、
      それを `dongle.py palette --wait 600` に渡す（2026-10-21 から。値は GIF から出たものなので、commit、PR、
      文書には決して書かない。「Privacy: sprite」の節）。daily effect（t-2d9r）: `dongle.py effect --daily` は、
      同じ run の 4 番目の段で、palette の後に動き、その日の押下の effect を色なしで選ぶ。選ぶのは、
      `scripts/lantern_line.py` の `DAILY_EFFECTS`（`EFFECTS` から `thin-ring` と `layer-keys` を除いた 9 つ）
      から、その土地の日付の `toordinal()` をその数で割った余りによる。状態のファイルは無く、同じ日付なら、
      どのマシンでも同じ名前になる。layer keys は、単独では押下で何も光らないので、
      この順番には決して入らない（t-gwsw の重ね方）。thin ring も入れない。打った half では crossing ring
      と同じキーが光り、stain も同じ輪を描くので、その日の見え方が、この 2 つの日と変わらない（t-q3e3）。どちらも、
      名前を付ければ選べる。こうして half は、毎朝、その日の palette で新しい effect を描く。保存してあった
      layer keys の pick は、これで置き換わる。新しい押下の effect は、`EFFECTS` に入ればこの順番に入る。
    - ZMK の split transport は、behavior を node の名前で指す。そのため `palette`、`hit`、`layer`、`effect`、
      `intro`、`tempo` は、imprint の 3 つの target すべてで同じ node になる（keymap の behavior）。dongle は、
      module の palette、pick、hit、layer の側を build する（Prospector Dongle は、module のどれも build
      しない）。dongle は、half の電池の report のたびに、その 1 秒後に palette と pick を送り直す。最初の
      report は、再接続のたびに来る（ZMK 4dd95d78 は、central の側では接続の event を出さない）。そのため、
      離れていた half も、戻れば全部を受け取る。half が NVS に書くのは、palette か pick が変わったときだけ。
      切断も、0 の report として数える（module の `src/palette.c`）。ZMK は、いない half へのその送り直しを
      捨て、dongle の log に最大 6 行の `Source not connected` を出すが、異常ではない。返事の `ok` が示すのは、
      dongle が保存して queue に入れたことで、half が受け取ったことではない。palette は、何色で設定しても
      （送らなかった slot は黒に消され、half は黒を slot 0 として見せる）、送り直しでも、half ごとに 3 つの
      split invocation（1 つに 2 slot）を queue に入れる。pick は、1 つにつき 1 つを加える。そのため、
      `config/imprint_dongle.conf` は `CONFIG_ZMK_SPLIT_BLE_CENTRAL_SPLIT_RUN_QUEUE_SIZE=12` を設定する（half
      ごとに 6 つで、両方を同時に送り直せる。大きさは、module の `src/pick.c` が assert する）。ZMK の既定は
      5 である。いっぱいの queue への put は、はけるのを 100 ms 待ってから、最も古いものを捨てる。それが
      起きるのは、応答しなくなった half で queue がはけないときだけで、空いている link では決して起きない。
    - hit: dongle は、それぞれの half のキーの押下を、behavior の node `hit`（module の `src/hit.c`。node
      があると `CONFIG_LANTERN_HIT` が入る）を通して、もう一方の half に中継する。送る先は、link の peripheral
      latency が 0 の half だけ。half は、USB から給電されている間、それを求める（module の `src/latency.c`）。
      そのため、電池で動いていて暗い half には、何も届かない。crossing ring は hit を必要とする。beams の行に
      沿う beam は、hit で split を越える。thin ring、disc、water、dart、pinwheel、bars は、もう一方の half の
      押下を hit で描く。stain は hit で染め、tempo はもう一方の half の押下を hit で数える。wake は、idle
      で暗い half を hit で点ける（下の rail の不変条件）。
    - layer keys は、behavior の node `layer` を必要とする（t-6ttk。hit と同じく、node があると
      `CONFIG_LANTERN_LAYER` が入る）。keymap が動くのは dongle なので、dongle が half に送る。送るのは、
      `layers` の組に名前があり、押さえている中で最も上にある layer が、独自の働きを bind しているキーと、その
      色の palette の slot である。独自の働きとは、`&none` でも `&trans` でもなく、そのキーの Base と同じ
      behavior と parameter でもないもの。slot は `config/imprint_behaviors.dtsi` にある: Number が 0、Symbol
      1 が 1、Symbol 2 が 3、Function が 4、Vkey LL と LM が 1、Vkey RM と RR が 3。arrow layer は入れていない。
      layer は、組に名前がある中で最も上の layer になってから 60 ms 後に送り、どの layer も無くなったことは、
      すぐに送る。module の relay queue（その `src/relay.c`。hit と共有）から latency 0 の half に送り、link が
      latency 0 になった half には、もう一度送る。half は、link か USB の給電が無くなるとそれを捨て、どれも
      保存しない（module の `src/layer.c`）。そのため、Number、Symbol 1、Symbol 2、Function は右の half の
      キーだけを光らせ（10、16、16、12 個）、Vkey layer はどれも half ごとに 15 個を光らせる。押さえている Ctrl
      か Alt の親指キー（`TU_LL`、`TU_LM`。modifier と一緒に Vkey layer を押さえる）も、その Vkey layer のキーを
      光らせる。2026-10-28 に実機で（3 つとも zmk-vfx-lantern 959f194 の試しの image、pick は `layer-keys`
      だけ）、ユーザーが見て OK とした。
    - heatmap は、2026-11-02 に実機で（3 つとも zmk-vfx-lantern e470587 の試しの image、pick は `heatmap` だけ、
      両方の half で打鍵）、ユーザーが見て OK とした。footprints（bit 9。その朝に faedf33 の試しの image で見て
      OK となり、#305 のために main に入っていた）は、同じ日に、heatmap に替えて外した。「押した後も点いたままの
      キー」の 2 つのうち、ユーザーが残したのは 1 つだった。そのため、bit 9 の保存済みの pick は既定になる。
    - script は、west.yml の remote `akira-toriyama` の project をすべて同じに扱う（`stamp.py pins`。t-66ww、
      2026-10-19）。stamp はその tree id を取り、どの build もその clone を pin に checkout し、
      `build-zmk.sh --module <dir>` はその手元の tree を build する。そのため、3 つ目の module に script の
      変更は要らず、その project をこの 2 つと同じ形で書くだけでよい（最初に `- name:`、
      `remote: akira-toriyama`、`revision:` は commit の完全な SHA。branch や tag では、`stamp.py pins` と build
      が失敗する。glossary: own module）。
- **ZMK は `main` を追い、tag は決して使わない**。ZMK の勧めには反する。HWv2 の `assimilator-bt` は Zephyr の
  新しい hardware model を必要とし、`v0.3.0` は `arch.cmake` で失敗した: `Could not find ARCH=cyboard`
  （2026-05-17）。
- **この repo に board や shield を置かない**: `imprint_dongle` は、Cyboard#19 で upstream に入った
  （2026-07-28 に merge）。canon の分は `config/imprint_dongle.{conf,overlay}`。
- **eiji: [config/eiji_macros.dtsi](config/eiji_macros.dtsi) が、`en_*` の label の唯一の正本**:
  `python3 scripts/gen-eiji-drawer-map.py` が、`keymap_drawer.config.yaml` の AUTO-GENERATED のブロックを
  書き（印の間は決して編集しない）、`verify-eiji-sync.yml` が照合する。
- **vkey: [config/imprint.keymap](config/imprint.keymap) の `&vkey <id>` が、唯一の正本**（node は
  `config/imprint_behaviors.dtsi`）: `python3 scripts/gen-vkey-aliases.py` が、chord の `[v-key-aliases]`
  のための `config/vkey-aliases.toml` を書き（dotfiles には手で貼る）、`verify-vkey-sync.yml` が照合する。id
  は、`0x01` と、Vkey layer ごとに 30 個のブロックで、`0x10`、`0x30`、`0x50`、`0x70` から始まる（最後は
  `0x8D`）。`0xA0`-`0xBF` は、別の repo の ist dongle のもの。chord は、ホストごとに 1 つの名前空間で id を
  割り当てるので、id を使い回すと ist のボタンが動く。`decode()` はほかの id を断る。
- **USB の product string `Imprint Dongle` は契約である**: chord の `VKeyHIDSource` は、これで dongle を
  見つける。flash-dongle.sh / dongle.py（`scripts/usb_devices.py` の `DEVICES`）は、装置か image に firmware
  stamp が無いときに、これで見つける（2026-10-19 から、先に stamp が target を示す）。VID/PID の
  `0x1D50`/`0x615E` は ZMK の既定で、3 つの dongle がすべて同じだからである（Imprint Dongle と ist dongle を
  1 台の Mac で、2026-09-24。Prospector Dongle の shield が設定するのは product string だけ）。この文字列は、
  upstream の shield の `ZMK_KEYBOARD_NAME` から来る。`config/` で、これに `CONFIG_ZMK_KEYBOARD_NAME` を決して
  設定しない。upstream が改名したら、chord の `productName` と `DEVICES` を同時に変える。
- **USB の manufacturer string は firmware stamp の `ZMK Project (canon <shield> <12 hex><variant>)` である**
  （`scripts/stamp.py`、glossary）。この repo がその target の build に渡すものを、中身で digest にしたもの。
  含むのは、`build.yaml`、`config/west.yml`、`scripts/zmk-west.sh`、すべての `patches/*/*.patch`、ZMK の候補の
  規則がその shield と board のために読む `config/` のファイルとその include、own module の pin の SHA の
  代わりにその tree id。upstream は含めない。`<variant>` は、image の接尾辞から先頭の `-sprite` を除いたもの。
  #263 から #266 の manifest（zmk-vfx-lantern が入った最初のもの）は、その SHA を文字として hash していた。
  それで flash した装置は、t-66ww からは、もう一度 flash するまで `off-main` と出る。コメントと空白の連なりは、
  `config/`、`build.yaml`、`west.yml`、`zmk-west.sh` から落とす（Kconfig の `# CONFIG_X is not set` を除く）。
  そのため、`config/` のコメントだけの変更は、どの stamp も変えない（#248）。patch は当たる形で hash し、
  zmk-west.sh のメッセージも数えるので、#242 は stamp を動かした。pin bump は、half も含めて 4 つの target
  すべての stamp を動かす。`config/` で `CONFIG_USB_DEVICE_MANUFACTURER` を決して設定せず、文字列は
  126 文字未満に保ち（USB string descriptor の bLength）、`--tag sprite` は決して使わない。`dongle.py check`
  は、`kUSBVendorString` で読み（「USB Vendor Name」では決して読まない）、work tree の `stamp.py` を通して
  `origin/main` と比べる（`ALGORITHM` を上げると、flash 済みの装置はすべて、もう一度 flash するまで `off-main`
  になる）。その行と `--json` は、dotfiles の毎日の確認との契約である（t-ajkz: LaunchAgent
  `org.nixos.canon-firmware-check`、`system/modules/scripts/canon-firmware-check.py`）。確認は、10:00-21:00 の
  毎時に、wrapper の `canon-dongle` を通して動く。terminal-notifier の通知を 1 日 1 回出すのは、`current` でない
  装置があるとき、確認が失敗しているとき、装置が 7 日間見つからないとき。毎回の run で clone の `origin/main` を
  https で fetch し、work tree には触らない。macOS の keyboard type は、manufacturer ではなく VID、PID、country
  code に結び付き、chord は product string で照合する。そのため、stamp はどちらも変えない（Imprint Dongle、
  2026-10-13）。half も stamp を持つ。充電のために挿すと、同じように見せる（右の half、2026-10-19: product
  string なしで列挙され、stamp があれば target と一緒に報告される。無ければ、target なしで報告される）。
- **Cyboard の `ZMK_RGB_UNDERGLOW` の既定 `y` は、すべての target に届く**: zmk-keyboards の
  `boards/shields/imprint/Kconfig.defconfig` が、`SHIELD_` の guard の外で設定している。そのため、
  `zmk,underglow` の chosen node が無い target は、`rgb_underglow.c` の `#error` で失敗する（2026-09-25）。
  `config/imprint.conf` は、すべての imprint target に `CONFIG_ZMK_RGB_UNDERGLOW=n` を設定する。t-69g7 からは
  half も含む（zmk-vfx-lantern は自分で strip を塗り、`n` を assert する。ZMK の tick が
  塗り直してしまうからである。#268 までは、half の conf が module のために `y` に戻していた）。Prospector Dongle
  には、`config/prospector.conf` が設定する。
- **half の LED rail（assimilator-bt の P1.02）は zmk-vfx-lantern のもので、ZMK の `ext_power` driver
  のものではない**: `config/lantern_rail.dtsi`（両方の half の overlay）は、board の `EXT_POWER` の node を
  無効のままにする。module が受け取るまで hog で pin を low に保ち、`lantern,rail` の node を宣言する。
  `imprint_left.conf` / `imprint_right.conf` は `CONFIG_ZMK_IDLE_TIMEOUT=300000` を持つ。これは module の idle
  の規則（`CONFIG_LANTERN_OFF_WHEN_IDLE`、その既定）で使う時間である。half にキー、sensor、pointing の入力が
  無く、もう一方の half のキーの押下も無いまま 5 分たつと、LED は USB につながっていても暗くなる。もう一方の
  half の押下は、dongle が hit として中継する（wake、`CONFIG_LANTERN_WAKE_ON_HIT`、`CONFIG_ZMK_SLEEP=n` のときの
  module の既定。t-6ttk、2026-11-01）。zmk-vfx-lantern 49e0eef までは、half がそれぞれ自分の分だけを数えていた。
  そのため、5 分触らなかった half は、もう一方を打っている間も暗いままで、crossing ring がそこで止まった
  （ユーザーの報告、2026-10-28）。2026-11-02 に実機で（zmk-vfx-lantern#34 の試しの image を両方の half に、
  timeout は 20 秒、pick は `cross-ring`）、timeout を過ぎた後に片方の half で 2 回押すと、2 回目の輪がもう
  一方に届いた。どちらの向きでも同じで、ユーザーが見て OK とした。暗くなった LED は、どちらかの half の次の
  入力でまた点く（起こした押下そのものは effect を描かず、次の押下が描く）。idle の half にケーブルを挿すと、
  intro を流し、次のキーかもう一方の half のキーまで、また暗くなる（ほかのものでは点かない理由は、module の
  source にある）。timeout は module ではなく ZMK のもの（ZMK の activity state が half 自身の入力をすでに
  数えていて、t-6ttk の effect も同じものを読む。wake は、もう一方の half の押下を、module の時計で同じ timeout
  と比べる。ZMK の activity は module から動かせないからである）。`CONFIG_ZMK_SLEEP=n` なので、half でこの
  timeout がほかに動かすのは、idle の間は止まる電池の sampling だけ（half の zmk.map、2026-10-19）。そのため、
  wake で点いたままの half は、電池を sampling しない。この node を決して有効に戻さない。driver は init で rail
  を入れ、設定の読み込みで、保存された `ext_power/state/EXT_POWER` を復元する。左の half の NVS は off を
  持っている（出荷時の keymap の `&ext_power EP_OFF`）ので、右の half が点いているのに左は暗いままだった
  （t-y4ec、2026-10-19）。それを消すには、bond も含めた設定のリセットになる。`&ext_power` や `&rgb_ug` のキーは
  置かない。dongle を通すと押下は half に決して届かず、underglow を切っているので `&rgb_ug` に driver は
  無い（zmk-vfx-lantern の CLAUDE.md）。電池で動いている間、rail は #207 からと同じく off（静止時の half ごとの
  電流は、入れて 10-18 mA、切って 0.79 mA。2026-09-15）。2026-10-19 に実機で（t-26y4、両方の half）: 電池では
  boot light の後に暗くなった。half ごとに、挿すと点き、抜くと暗くなった。USB での起動の間は、点いたままだった。
- **Imprint Dongle は、`CONFIG_BT_EXT_ADV` と、advertising set 2 つの pool で build する**:
  `CONFIG_BEACON_STATUS_BROADCAST`（`config/imprint_dongle.conf`）が、2 つ目の set のためにこれを選ぶ。host は、
  ZMK の legacy の `bt_le_adv_start()` も同じ pool から出す。そのため、この option は
  `CONFIG_BT_EXT_ADV_MAX_ADV_SET` の既定も 2 に上げる（`config/` に行は無い。2 未満の pool では、zmk-vfx-beacon
  の `BUILD_ASSERT` が失敗する）。代償は 3 つある。約 34 KB の flash と 11 KB の RAM。host が extended HCI
  command を使うこと。extended scan が近くの AuxPtr の field を追うこと。3 つ目については、ZMK の Zephyr の fork
  に upstream の 5ce9d0c621 が無い（正しくない `chan_idx` で assert になる。問題になったら、その commit を
  `patches/zephyr/` に持つ）。実機は 2026-09-26/27（t-eray）: 再接続は、5 回の再起動と half の電源の入れ直しを
  通して変わらず、advertising の error は 0、payload は 1 分に 255-269。
- **dongle は 2 つとも、同じ `XIAO-SENSE` の bootloader のボリュームを mount する。flash-watch.sh /
  flash-reset.sh は、最初に見つけた XIAO の bootloader に `imprint_dongle*.uf2` を、ほかのものに half の image
  を copy する**。それらが動いている間は、Prospector Dongle を決して bootloader に入れない。2 つの dongle を
  同時に入れることも、決してしない。flash-dongle.sh はこれを防ぐ（詳しくは、その header）。それらと lock を
  共有し、どれかの UF2 のボリュームが mount されている間は始めない。copy する先は、disk がその装置の USB の
  location にあるボリュームだけ。location は、bootloader に入っても変わらない（XIAO は 2026-09-26、half は
  2026-10-19）。名前でボリュームを選ぶことは、決してしない。half は 2 つとも `ASSIMILATOR` として mount
  されるからである（Adafruit UF2 bootloader 0.9.2）。1200 baud の入口を持つ最初の image と、失敗した run には、
  double-tap と `cp -X` が要る（README、docs/recovery.md）。
- **canon の装置の port の rate はコマンドである**: 1200 baud は、どちらの dongle も、どちらの half も、UF2
  bootloader に再起動させる（half は 2026-10-19 に見た、t-y6dz）。2400 は、Prospector Dongle に画面を送らせる。
  前者は zmk-vfx-beacon の `CONFIG_BEACON_BOOTLOADER_ON_1200_BAUD` で、その shield では入っている。
  2026-09-27 からは `config/imprint_dongle.conf` にもあり（製品の image も port を持つ）、2026-10-19 からは
  `config/imprint_left.conf` / `imprint_right.conf` にもある（port は `config/cdc_acm_port.dtsi` のもの）。
  後者は `CONFIG_BEACON_SCREEN_DUMP`。rate を設定するプログラムなら、どれでもこれを起こす（`stty`、serial
  monitor）。canon の装置の port を、どちらの rate でも、手で決して開かない。Imprint Dongle の port に 115200 で
  届く `palette …` か `effect …` の行も、コマンドである（zmk-vfx-lantern の `CONFIG_LANTERN_PORT`）。それを
  送るのは `dongle.py palette`、`effect`、`intro`、`tempo` だけで、どれも先に、1024 個の空白と改行を送る。port.c
  の `LINE_LIMIT` より長いので、dongle の行の buffer に残ったもの（terminal で打って送らなかった設定）は、改行で
  捨てられ、続きを足されて実行されることは決してない（t-tbrb。zmk-vfx-lantern の `tools/lantern_port.py` も
  同じものを送る）。これらのコマンドは、log reader が port を持っている間は断る。返事を取られるからである。port
  は、firmware stamp か、dongle の USB product string で探す。VID/PID や `/dev/cu.usbmodem*` の名前では決して
  探さない（名前は USB の location に従う）。入口は `USB_CDC_ACM` と `SERIAL` を select する。そのため、port
  （okay の `zephyr,cdc-acm-uart` の node）を失った target は Kconfig の段で止まり、入口なしで build
  されることは決してない。
- **split peripheral の slot index は、dongle が最初に聞いた順で決まり、保存される**: ZMK の
  `zmk_ble_put_peripheral_addr()`（`app/src/ble.c`）は、新しい advertiser を、pairing の前に、pairing が
  失敗しても、最初の空き slot に保存する。`reserve_peripheral_slot()`（`central.c`）は、Imprint Dongle の NVS の
  リセットまで、それを同じ slot に割り当てる（2026-10-04 に読んだ、ZMK 5b51501f）。これを使うのは、chord の
  split battery の `source` と、zmk-vfx-beacon の `src/status_broadcaster.c`（slot 0 → 左の byte）。slot 0 は
  左の half（2026-09-27、t-eray）。リセットの後は、左の half を先に pairing する（docs/recovery.md の B）。
- **生成されたファイルと道具が管理するファイルは、決して整形せず（`.prettierignore`）、生成された所を
  編集しない**: `keymap_drawer.config.yaml` の AUTO-GENERATED のブロック、`config/vkey-aliases.toml`、
  `keymap-drawer/imprint.{yaml,svg}`、`config/imprint.json`。keymap の入力を変える push の後に、Draw keymap が
  `keymap-drawer/` を branch に commit する。次の push の前に pull する。
- **README.md はユーザーのもの**: 指示が無ければ、事実だけを直し、構成は決して変えない。
- **配置には制約がある**: `config/` と `build.yaml` は root に置いたままにする（ZMK と west
  がそこにあるものとして読む）。この repo に board や shield を置くなら、root の `boards/` と
  `zephyr/module.yml` がまた要り、c49da40 が外した `-DBOARD_ROOT` / `-DDTS_ROOT` の flag も要る（2026-07-30）。
  `keymap_drawer.config.yaml` を `keymap-drawer/` の横に置くのは、keymap-drawer の既定。`scripts/` に
  subdirectory は作らない。glyph の `[[packages]]` は使わない（2026-09-10、t-ptp3）。4 つの image は 1 つの
  製品で（manifest、patch の組、draft が 1 つずつ。t-tbaf）、分けると、patch だけの修正（たとえば #148）がどの
  version も動かさなくなる。

## Privacy: sprite

- **この repo は public で、sprite の GIF は個人のもの。sprite name は、その題材の名前になる。** GIF と、GIF
  から作ったもの（sprite pack、frame、C の配列、preview、`shot` の PNG）を、commit、PR、issue、CI、release に
  決して入れない。次のものを、commit メッセージ、PR の title・本文・コメント、issue、release note、文書、code の
  コメント、test、workflow に決して書かない（zmk-vfx-beacon の CLAUDE.md の「Privacy: sprite」の節と同じ一覧。
  2 つを一緒に変える）:
  - ユーザーの GIF の path かファイル名、番号、rotation の中の位置、rotation の範囲か数、題材、sprite name
    かその文字のどれか。
  - ユーザーが見せた、build した、送った sprite について、見たり測ったりしたもの。canvas・ink・余白の大きさ、
    scale、delay、1 pixel あたりの bit 数。GIF・pack・image の byte 数、FLASH、RAM、pool に占める割合。
    animation、picture、frame。色、`colours` の行、色が入った slot、その色が光らせたキー。pack の page 数と、
    消去・転送・decode の時間。image の hash。名前の文字の種類、長さ、記号、描いた幅。collection の中の
    順位。
  - sender か sprite の build の行と、sprite やその転送についての装置の log の行（`sprite ...`、`begin: ...`、
    `end: ...`）。

  これらはどれも、public な collection と突き合わせると、どの GIF かを絞り込める。rotation は毎朝次の番号に
  進むので、日付のある事実が 1 つあれば、その後の日の sprite の推測も確かめられる。実機の記録には、
  装置がしたことを書く（sprite が出た、進んだ、代わりのものになった）。ここに書く数字は、log を読むときに照らす
  速さや範囲か、sprite box か collection 全体の数字か、test が自分で書いた GIF の数字に限る。
- picture の禁止が、これらのファイルが入るのを防ぐ（t-gm39、2026-11-08）。hub の reusable `picture-ban`（caller
  は `.github/workflows/picture-ban.yml`）は、次のどれかが track されていれば PR を失敗させる。名前か先頭の byte
  で分かる picture（GIF、PNG、JPEG、WebP、BMP）。sprite pack（`.spk`、埋め込み用の `.inc`）。sprite の出どころか
  `sprites/` directory を指す path。16 KiB 以上の binary（この repo は binary を track しない）。同じ script
  が、どの clone でも pre-commit hook になる（「commit、pull request、fleet のファイル」の節）。そのため、
  picture が履歴に入ることは決してない。赤い PR だけでは、履歴に残ってしまう。
- 手元だけのもの: `./scripts/build-zmk.sh prospector --sprite <gif>` は、`firmware/prospector-sprite.uf2` を
  書く（zmk-vfx-beacon の `CONFIG_BEACON_SPRITE_GIF`）。configure の段が、GIF を sprite pack に
  変換し（zmk-vfx-beacon の `tools/sprite_pack.py`。形式と理由は、その `docs/sprite-pack.md`。zmk-vfx-beacon
  fe32b13 から、t-4dsj）、GIF ではなく pack を埋め込む。player は、canvas と picture 0 を LVGL の pool に置く。
  pool の大きさは zmk-vfx-beacon の shield が決め、canon の image は sprite receiver を build するので
  64 KiB になる（receiver も sprite も無ければ 48 KiB。`config/prospector.conf` は決して設定しない）。GIF が
  収まらなければ、CMake が止め、収まる pool の大きさを示す。CI と release の `prospector.uf2` は sprite も名前も
  持たないが、flash してもどちらも消えない。sprite room は flash の後も残り、その pack が起動時に
  再生される（zmk-vfx-beacon の README。2026-10-13 に、flash-dongle.sh で pin どおりの image を入れた後に
  見た）。GIF は、ある repo の sparse clone で、その名前を挙げるのは、ユーザーの private の設定の repo の
  `sprite-sender/` だけである（`sender.json`、`clone.sh`。e-ehzy）。その repo も path も、ここに書かない。
  `shot` の PNG は `~/.cache/zmk-canon/shots/` に置く（[assets/README.md](assets/README.md)）。`assets/` の ignore の規則は、
  守りとして残す。
- [assets/sprite-name.py](assets/sprite-name.py) が名前を出す。`<number>.gif` なら、name dictionary にあるその
  番号の katakana の名前を、HP bar が表示できるときに使い、できなければ英語の名前を省かずに使う（t-rq9h。name
  dictionary は、`--sender-config` か `$SPRITE_SENDER_CONFIG` の config が指す）。それが無ければファイル名から
  取り（t-er81）、番号のファイルなら番号になる。この規則は zmk-vfx-beacon の `tools/name_dictionary.py` で、
  script は、build-zmk.sh が `--tools` で渡す `tools/` から import する（pin した clone のものか、`--module` の
  tree のもの）。build-zmk.sh は、名前を Kconfig の fragment の `CONFIG_BEACON_SPRITE_NAME` として
  渡す（`cfgrepo/.sprite/sprite.conf`、`EXTRA_CONF_FILE`）。`-DCONFIG_...` では決して渡さない。configure の段が
  失敗すると、west がそれを出すからである（2026-09-29 に再現した）。sprite について build-zmk.sh が出すのは、GIF
  の大きさ、名前が katakana か ASCII か、`images:` の行の sprite の image の sha256 とその FLASH の使用量だけ。
  使用量は pack の大きさだけ増える。zmk-vfx-beacon の build は `Sprite:` の行（canvas、1 pixel あたりの bit 数、
  色、picture、frame、byte 数）を出し、flash-dongle.sh の `DONE` の行は sha256 をもう一度出す。これらはすべて
  最初の項目に当たるので、PR に貼る `images:` の行は、sprite の無い build のものだけにする。`cfgrepo/.sprite/`
  と、sprite の build の directory（`zephyr/.config`、`zephyr/include/generated/zephyr/autoconf.h`、image、
  `modules/zmk-vfx-beacon/beacon_sprite.spk` と `beacon_sprite_pack.inc`）は、GIF、pack、名前を持っている。
  そこから決して表示したり貼ったりしない。画面の配置（zmk-vfx-beacon の README、glossary）は、ユーザーが
  選んだもの（t-dzxf。t-er81、12 の試作のうちの配置 M。t-rq9h、2026-10-26: sprite name は HP bar の上の中央に
  置き、katakana の名前は katakana font、ASCII の名前は unscii 16）。頼まれたときだけ変える。

## commit、pull request、fleet のファイル

- commit（[CONTRIBUTING.md](https://github.com/akira-toriyama/.github/blob/main/CONTRIBUTING.md)）: glyph の
  `<:gemoji:>[(scope)]<sigil> <subject>`。sigil が version の信号で（`=` は無し、`~` は patch、`^` は minor、`!`
  は major。`%` は 1.0 を過ぎると `!` として働く）、gemoji は何も決めない（`glyph emoji`）。subject は英語の
  命令形で、小文字で始める。PR の title（squash の subject）も lint される。push の前に
  `glyph lint --range origin/main..HEAD` をかける。clone ごとに 1 度、`glyph hook install` と
  `bash ../.github/scripts/picture-ban-check.sh --install-hook` を実行する。後者は picture の禁止の pre-commit
  hook で、この clone の横にある hub の clone から動かす。worktree は、その clone の hook を共有する。hub の
  clone の場所が変わると、hook は commit を失敗させ、入れ直し方を示す。
- public な repo で、無料の Actions の時間を使う。PR の gate は、決定的な check だけにする。今あるのは、build、
  build-scope-test、keymap-test、tools-test、commit-lint、shellcheck、verify-eiji-sync、verify-vkey-sync、
  draw-keymap の `fail_on_error`。ほかに、actionlint、zizmor、repo-policy、picture-ban、review-gate、taplo、
  textlint。有料の API を呼ぶ workflow は決して足さない。Claude の review は手元で行う。main
  の ruleset が求めるのは、`lint / lint`、4 つの build すべて（prospector のものは 2026-10-04 から）、
  `picture-ban / picture-ban`（2026-11-08 から）、`review-gate / gate`、`repo-policy / repo-policy`。新しい
  build.yaml の target は、これに加える。
- fleet が管理し、ここでは決して編集しないもの（akira-toriyama/.github の fleet-sync が上書きする）:
  `.github/workflows/{actionlint,commit-lint,repo-policy,taplo,task-lane,version-preview,zizmor}.yml`、
  `.github/zizmor.yml`、`.github/dependabot.yml`、`docs/commit-convention.md`。`glyph.toml` は、glyph v3 の
  `glyph init --gemoji --v1-window` から来たもので、手で編集してあり（#197）、v1 を受け入れる期間の設定は
  外してある。編集はよいが、決して生成し直さない。
