# keyboardライブラリによるグローバルホットキー検知の不具合とその原因

## 1. 目的と背景

Windows上でPythonのkeyboardライブラリを利用した常駐アプリにおいて、起動直後は正常に動作するグローバルホットキーが、数分後に反応しなくなる現象について整理する。特に複合キーの判定原理と、ポーリング方式によって改善する理由を理解することを目的とする。

Text Input HelperではCtrl + Shift + Spaceで定型文選択画面を表示する。旧版ではポーリング方式を採用していたが、システムトレイ常駐化に伴い次の方式に変更した。

```python
keyboard.add_hotkey(
    "ctrl+shift+space", on_hotkey,
    suppress=True, trigger_on_release=True
)
```

数分後に反応しなくなる症状が発生し、旧版のポーリング方式に戻したところ改善した。Queueによるスレッド間通信とシステムトレイ常駐は維持した。

この結果は検知方式に問題がある可能性を示すが、直接原因を確定するログは取得していない。長時間安定性も別途確認が必要である。

## 2. キー入力は押下と解放のイベントから成る

キー入力は単なる文字ではなく、キーを押した（KEY_DOWN）、離した（KEY_UP）というイベントとして扱われる。CtrlやShiftは他のキーの意味を変える修飾キーである。

Windows版keyboardは低レベルキーボードフック（WH_KEYBOARD_LL）を利用してイベントを取得する。自分のウィンドウが非アクティブでも入力を監視できる。

```text
キーボード・USB HIDスイッチ
    ↓
Windowsの入力処理
    ↓
低レベルキーボードフック
    ↓
keyboardライブラリの状態管理・判定
    ↓
Pythonのコールバック
    ↓
Queue → Tkinterメインスレッド
```

## 3. 内部の押下状態管理

keyboardのソースコードでは `_pressed_events` という辞書で押下中と認識しているキーの情報を保持する。キーのスキャンコードをキーとしてイベント情報を記録し、解放イベントで該当項目を削除する。

次は理解用の簡略モデルであり、実際のライブラリのコード全文ではない。

```python
pressed_keys = set()

def key_down(key):
    pressed_keys.add(key)

def key_up(key):
    pressed_keys.discard(key)
```

正常な状態遷移は次のようになる。

| イベント | 内部の押下キー集合 |
|---|---|
| 初期状態 | 空集合 |
| Ctrlを押す | Ctrl |
| Shiftを押す | Ctrl, Shift |
| Spaceを押す | Ctrl, Shift, Space |
| Spaceを離す | Ctrl, Shift |
| Shiftを離す | Ctrl |
| Ctrlを離す | 空集合 |

内部状態は物理キーを毎回直接調べた結果ではなく、受信したイベントを積み重ねた結果である。この違いが重要である。

## 4. add_hotkeyの完全一致判定

keyboardの通常の単一ステップのホットキー処理では、押下中のスキャンコードをソートしてタプルにし、登録済みの組み合わせに対応する処理を検索する。

```python
hotkey = tuple(sorted(_pressed_events))
```

左右のCtrlなどの候補は登録時に展開される。実際の処理には入力抑制、複数ステップ、解放時判定なども存在するため、以下は基本原理を示すモデルである。

```python
registered = {"ctrl", "shift", "space"}
pressed = {"ctrl", "shift", "space"}
print(pressed == registered)  # True

pressed.add("l")
print(pressed == registered)  # False
```

必要なキーがすべて押されていても、余分なキーが集合に含まれると一致しない。これは正常な追加キーが押されている場合にも起こり得る。問題は、実際には離したキーが内部に残っている場合である。

## 5. 解放イベントの欠落による不具合

例えばWin + LでWindowsをロックした場合、デスクトップの切り替えなどによってキー解放イベントが監視側に届かないことがある。GitHub Issue #223ではWinキーやLキーが内部状態に残る現象が報告されている。

| 操作 | 実際の押下状態 | 内部の押下状態（異常例） |
|---|---|---|
| Win + Lを押す | Win, L | Win, L |
| ロック中に離す | なし | Win, L |
| ロック解除 | なし | Win, L |
| Ctrl + Shift + Spaceを押す | Ctrl, Shift, Space | Win, L, Ctrl, Shift, Space |

```text
登録した組み合わせ : Ctrl + Shift + Space
内部の組み合わせ   : Ctrl + Shift + Space + Win + L
                                      ↓
                               完全一致しない
                                      ↓
                         コールバックが実行されない
```

余分なキーの解放イベントが取得されるなどして状態が修正されない限り、目的のキーを何度押しても反応しない可能性がある。アプリ再起動で内部状態が初期化されることも、この仮説と整合する。

複合キーは複数の押下・解放を扱い、修飾キーは通常操作でも頻繁に使われるため、状態管理や入力抑制が複雑になる。ただし単一キーでも余分なキーの残留による不一致は起こり得る。経過時間そのものが原因とは限らず、その間に状態異常を起こすイベントが発生するという説明である。

## 6. is_pressedによるポーリングが改善につながる理由

`is_pressed()` は指定したキーが内部の押下状態に含まれるかを確認する。完全一致とは異なる。

```python
ctrl = keyboard.is_pressed("ctrl")
shift = keyboard.is_pressed("shift")
space = keyboard.is_pressed("space")
if ctrl and shift and space:
    # ホットキー成立
    pass
```

| 内部の押下状態 | add_hotkey | 個別is_pressed |
|---|---|---|
| Ctrl, Shift, Space | 成立 | 成立 |
| Ctrl, Shift, Space, L | 不成立 | 成立 |
| Ctrl, Shift, Space, Win | 不成立 | 成立 |
| Ctrl, Shift, Space, Win, L | 不成立 | 成立 |
| Ctrl, Shiftのみ | 不成立 | 不成立 |

この表は単一ステップの基本判定を示す。個別のis_pressedは呼び出しごとに状態を読むため、厳密に同一時点のスナップショットとは限らない。

ポーリングが有効なのは、周期的に調べること自体よりも、無関係なキーを判定から除外できることが重要である。反面、Ctrl自体が押されたままと誤認識されると、実際にはCtrlを押していなくても成立する可能性がある。また、本当に追加キーを押している場合も成立する。短い押下を見逃す可能性もある。

## 7. 実際の改造方式

旧版の方式を復活させ、Queueと終了通知を維持した。以下は監視処理の例であり、アプリ全文ではない。

```python
def hotkey_worker():
    hotkey_pressed = False
    trigger_blocked = False
    try:
        while not stop_event.is_set():
            modifiers_pressed = all(
                keyboard.is_pressed(key) for key in ("ctrl", "shift")
            )
            if modifiers_pressed:
                if not trigger_blocked:
                    keyboard.block_key("space")
                    trigger_blocked = True
                trigger_pressed = keyboard.is_pressed("space")
                if trigger_pressed and not hotkey_pressed:
                    hotkey_pressed = True
                    command_queue.put("show")
                elif not trigger_pressed:
                    hotkey_pressed = False
            else:
                hotkey_pressed = False
                if trigger_blocked:
                    keyboard.unblock_key("space")
                    trigger_blocked = False
            stop_event.wait(0.01)
    finally:
        if trigger_blocked:
            keyboard.unblock_key("space")
```

10msを目安に監視し、押下状態の変化で多重検知を抑える。CtrlとShiftが押された段階でSpaceをブロックし、終了時には解除する。非常に素早い同時押しではブロックが間に合わない可能性がある。ポーリング周期は厳密なリアルタイム保証ではない。

## 8. suppressとtrigger_on_releaseの影響

`suppress=True` はホットキー入力を他アプリに伝えないための設定である。例えばExcelなどで独自のショートカットが実行されることを防ぐ目的がある。

keyboard内部では修飾キーの入力抑制に free、pending、suppressed、allowed といった状態を用いる。ホットキーが成立するか未確定な段階で入力を保留し、成立状況に応じて抑制や通過を処理するため、単純な入力監視より複雑になる。

`trigger_on_release=True` は解放時にコールバックを実行する設定であり、解放イベントの正常な取得も必要になる。これらが今回の直接原因とは確定していないが、切り分けるべき要因である。

## 9. Windowsによるフック解除という別の原因

MicrosoftのLowLevelKeyboardProc公式資料では、低レベルフックの処理がLowLevelHooksTimeoutを超えると、Windows 7以降では通知なしにフックが解除されることがあると説明されている。Windows 10 Version 1709以降ではタイムアウト設定の上限は1000msである（常に1000msとは限らない）。

```text
フック処理の遅延 → タイムアウト → フック解除
                                    ↓
                 アプリは生存するが新規イベントが届かない
```

フック経路での長時間計算、通信、DBアクセス、ロック待ち、GUI待ちなどが問題になり得る。ただしすべてのコールバックがフックのスレッドで直接実行されるわけではない。特に入力抑制を伴う処理には注意する。

Queueに要求だけを登録する設計は検知側の処理を短くできるが、フック解除そのものを完全に防ぐ保証はない。

重要なのは、is_pressedも同じフックに依存することである。フックが解除されれば内部状態の更新が止まり、ポーリングでも正常な検知はできない。今回ポーリングで改善した事実からは、まず完全一致判定や入力抑制に関する問題を疑うのが妥当だが、フック解除を否定する証拠ではない。

## 10. F13単一キーの場合

```python
keyboard.add_hotkey("f13", on_hotkey)
```

F13は修飾キーが不要で、通常は入力抑制も不要にできる。他のアプリとの競合も比較的少ない。しかし、通常の単一ステップのadd_hotkey判定ではF13だけの集合と照合するため、無関係なキーが内部に残ると成立しない可能性がある。

| 内部状態 | add_hotkey("f13") | is_pressed("f13") |
|---|---|---|
| F13 | 成立 | 成立 |
| F13, L | 不成立 | 成立 |
| F13, Ctrl | 不成立 | 成立 |

フック解除の影響も共通である。F13の方が修飾キー管理や入力抑制の問題を減らせるが、発生頻度の比較データは今回得られていない。F13なら安全と断定できない。

単一キーでは `keyboard.on_press_key("f13", callback)` も候補となる。これはF13の押下イベントを直接扱い、全キー集合の完全一致を要求しない。ただしフック依存は残り、長押しによる繰り返しイベントにも注意する。

## 11. 代替方式と今後の検証

| 方式 | 判定 | フック依存 | 主な注意点 |
|---|---|---|---|
| add_hotkey | 組み合わせ照合 | あり | 余分なキーの状態、入力抑制 |
| is_pressed | 包含判定 | あり | 対象キーの状態異常、短い入力 |
| on_press_key | 個別イベント | あり | 長押し、複合キーは別途判定 |
| RegisterHotKey | Windowsが判定 | 自前の低レベルフック不要 | 登録競合、メッセージループ |
| GetAsyncKeyState | Windowsの現在のキー状態 | 自前の低レベルフック不要 | 短い入力、入力抑制不可 |

RegisterHotKeyはWindows標準のホットキー登録APIであり、成立時にWM_HOTKEYを通知する。MOD_NOREPEATで繰り返し通知を抑制できる。Python標準のctypesから利用できる。登録失敗の確認や解除処理が必要である。

GetAsyncKeyStateはWindowsのキー状態を直接取得するAPIである。F13の仮想キーコードは0x7Cである。

```python
import ctypes
import time

previous = False
while True:
    pressed = bool(ctypes.windll.user32.GetAsyncKeyState(0x7C) & 0x8000)
    if pressed and not previous:
        print("F13を検知")
    previous = pressed
    time.sleep(0.01)
```

短い押下を見逃す可能性や、非アクティブなデスクトップ等で取得できない制約がある。いずれのAPIも今回のアプリで長時間検証した結果ではない。

## 12. 不具合の切り分け手順

| 確認段階 | 確認方法 | 異常時に疑う箇所 |
|---|---|---|
| Windowsの入力 | GetAsyncKeyState | USB機器、Windows、デスクトップ等 |
| keyboardのイベント | 同一プロセス内の対象キーのイベント診断 | フック、ライブラリ |
| ホットキー成立 | コールバック到達ログ、内部状態の診断 | 完全一致、状態管理、抑制 |
| アプリ処理 | Queue登録・取得、GUI更新ログ | スレッド間通信、GUI |

別プロセスのkeyboardが正常でも、問題のプロセスのフックが正常とは限らない。可能なら不具合発生中の同一プロセスで診断する。`_pressed_events` は非公開実装であり、診断用に限って扱い、安易に書き換えない。ログは対象キーや診断情報に限定し、パスワード等の入力内容を保存しない。

長時間試験では24～72時間の連続動作、ロック解除、スリープ復帰、USB抜き差し、他のキーとの同時操作、短い押下、長押し、CPU高負荷を確認する。検知回数と実際の操作回数を比較し、取りこぼしと多重検知を記録する。

## 13. 調査資料・参考文献

以下は直前のネット調査で参照した資料である。今回のまとめ作成時に再検索は行っていない。Issueは利用者の報告であり、すべてが同じ原因と確定したものではない。

- [Issue #223: Hotkeys stop working after windows locks & unlocks](https://github.com/boppreh/keyboard/issues/223) — ロック解除後の押下状態残留。
- [Issue #326: sticking keys after registering global hotkeys](https://github.com/boppreh/keyboard/issues/326) — 修飾キーの状態異常と入力抑制に関する報告。
- [Issue #22: Support for key suppression](https://github.com/boppreh/keyboard/issues/22) — 入力抑制に関する議論。
- [keyboard/__init__.py](https://github.com/boppreh/keyboard/blob/master/keyboard/__init__.py) — 押下状態、ホットキー照合、is_pressed、入力抑制の実装。
- [keyboard/_winkeyboard.py](https://github.com/boppreh/keyboard/blob/master/keyboard/_winkeyboard.py) — Windowsのフック実装。
- [Microsoft: LowLevelKeyboardProc](https://learn.microsoft.com/en-us/windows/win32/winmsg/lowlevelkeyboardproc) — フックのタイムアウトと解除。
- [Microsoft: RegisterHotKey](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-registerhotkey) — OSによるホットキー登録。
- [Microsoft: WM_HOTKEY](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-hotkey) — ホットキー通知。
- [Microsoft: GetAsyncKeyState](https://learn.microsoft.com/en-us/windows/win32/api/winuser/nf-winuser-getasynckeystate) — キー状態取得と制約。

ソースコードの説明は調査時の実装に基づく。実際にインストールされているバージョンと一致するかは別途確認する。

## 14. 結論と開発方針

確認された事実は、keyboardの通常のホットキー判定が押下キー集合の完全一致に依存すること、is_pressedが包含判定を行うこと、解放イベントの欠落による状態異常が報告されていること、Windowsには低レベルフックを通知なしに解除する仕様があることである。

今回のText Input Helperでは、無関係なキーの残留や入力抑制に関連する状態異常が有力な原因候補である。ただし実機の異常時ログがないため直接原因は未確定である。

既存アプリでは改善実績のあるポーリング方式とQueueを維持する。新規Windows専用アプリではRegisterHotKeyを第一候補として検証し、F13用途ではGetAsyncKeyStateやon_press_keyも比較する。F13は有利な点があるもののadd_hotkeyの根本的な依存関係は残る。

現場の通知ブザー停止と人身安全に関わる非常停止は区別する。非常停止などには安全規格に適合したハードウェアを用いる。

**重要な教訓：ホットキーが反応しないことと、Windowsがキー入力を認識していないことは同じではない。入力取得、内部状態、組み合わせ判定、アプリ処理を分離して考えることが重要である。**
