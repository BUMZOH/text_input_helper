# is_pressed()を利用したグローバルホットキーの検知
# ポーリング方式によるGUI版（ウィジェット直接操作の比較用）
# 注意：別スレッドからのTkinter操作は実用アプリでは非推奨

import keyboard
import time
import tkinter as tk
from threading import Thread


def monitor_hotkey(label):
    # 前回のキー押下状態を初期化
    previous = False

    while True:
        # 現在のキー押下状態を取得（包含判定）
        pressed = keyboard.is_pressed("ctrl+shift+space")

        # 立ち上がり検知（False → True）
        if pressed and not previous:
            # 監視スレッドから直接ウィジェットを操作
            label.config(text="Ctrl+Shift+Spaceを検知しました")

        # 今回の押下状態を次回の判定用に保存
        previous = pressed

        # CPU負荷を抑えるため10ms待機
        time.sleep(0.01)


def main():
    # GUIの作成
    root = tk.Tk()
    root.title("Global Hotkey Test")
    root.geometry("500x120")

    label = tk.Label(root, text="入力待ち...", font=("Meiryo", 12))
    label.pack(pady=15)

    # 表示を初期状態に戻すボタン
    button = tk.Button(
        root,
        text="リセット",
        command=lambda: label.config(text="入力待ち...")
    )
    button.pack()

    # 別スレッドでキー監視を開始
    thread = Thread(target=monitor_hotkey, args=(label,), daemon=True)
    thread.start()

    # メインスレッドでGUIを動作させる
    root.mainloop()


if __name__ == "__main__":
    main()