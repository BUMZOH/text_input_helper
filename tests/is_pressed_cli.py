# is_pressed()を利用したグローバルホットキーの検知
# ポーリング方式による最小構成のサンプルプログラム

import keyboard
import time


def main():
    print("Ctrl+Shift+Spaceの入力待ち... (Ctrl+Cで終了)")

    # 前回のキー押下状態を初期化
    previous = False

    while True:
        # 現在のキー押下状態を取得（包含判定）
        # 指定した3つのキーがすべて押されていればTrue
        pressed = keyboard.is_pressed("ctrl+shift+space")

        # 立ち上がり検知（False → True）
        # キーを長押ししても1回だけ処理を実行する
        if pressed and not previous:
            print("Ctrl+Shift+Spaceを検知しました")

        # 今回の押下状態を次回の判定用に保存
        previous = pressed

        # CPU負荷を抑えるため10ms待機
        time.sleep(0.01)


if __name__ == "__main__":
    main()