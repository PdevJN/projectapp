# 実装上の注意(ファイル形式・構成の約束)

> `CLAUDE.md` から分けた仕様。ここが現在の仕様の正。仕様を変えたら、該当するファイルを更新する。

## 実装上の注意

- 起動は `uv run projectapp`(ネイティブウィンドウのみ。既定)・`--mode web`(ブラウザのみ)。Web は `127.0.0.1` 固定、`--port` で変更。認証はないので LAN には出さない。ブラウザからでは、ネイティブ専用の機能(ダイアログ)は使えない(`web`では通知で断る)
- 描画は NiceGUI の要素と CSS による自前描画とする(外部のガントライブラリは使わない)
- lint と整形は ruff(`uvx ruff check`・`uvx ruff format src test`。依存には入れず、設定は`pyproject.toml`の`[tool.ruff]`)。実装の完了時に、全テストと合わせて実行する(`.claude/RULE.md`)
- 日時から位置への変換や日程計算は、NiceGUI から切り離した純粋関数(`timeline.py`)にする
- プロジェクトファイルの先頭に`version`(整数。現在 27。27 でプロジェクトの`start_delay_cap`・`start_delay_propose`〔着工遅れの日数の上限と仕切り直しの提案。要望 166〕とスナップショットの着工遅れの`capped`を、26 でスナップショットの`start_delays`〔参照先の着工遅れ。要望 167〕を、25 でプロジェクトの`baseline`〔元の計画。要望 164〕を、23 でプロジェクトの`actual_time_optional`を、24 でプロジェクトの着工遅れの設定(`start_delay_enabled`・`start_delay_style`・`start_delay_grace`・`start_delay_color`)を足した。8 でメンバーの`work_days`を、9 でタスクの`parameters`を、10 でタスクの`weekly_crew`を、11 でプロジェクトの`reference_mode`とタスクの`ref_project`・`ref_snapshot`〔種別`プロジェクト参照`〕を、12 でプロジェクトの`plantuml_overload_notice`を、13 でプロジェクトの`ratio_limit_upper`・`ratio_limit_lower`〔相対比率の上限・下限〕を、14 でメンバーの稼働日のメモ〔`work_days[].note`〕を、15 でイベントの`closed`〔稼働日を休みにする〕を、16 でメンバーの`ratio_unclamped`〔丸め対象外〕を、17 でプロジェクトの`teams`とメンバーの`teams`〔チームと所属〕を、18 でイベントの色に`#rrggbb`を許した、19 でメンバーの`warning_limit`〔警告の件数の閾値〕とスナップショットの`warned`〔警告のタスク数〕、20 でタスクの`extra_efforts`〔追加工数の履歴。`day`・`hours`・`reason`〕、21 でプロジェクトの`history`〔変更履歴。`task`・`at`・`changes`〕と`history_since`〔履歴を記録し始めた日時〕、22 でタスクの`daily_crew`〔日ごとの担当。週の添字 → 7 日ぶんの担当〕)を保存する。`history`は追記のみのイベント列で、通常タスクの`status`・`progress`・`effort`の変化を、1 回の編集・1 タスクにつき 1 件(変えた項目の前後。作成は前が`null`)で残す。通常タスクが分解でまとめになって残るときは、各項目の後が`null`の退場のイベントを残す。削除したタスクの分も残し、元に戻す・やり直しで一緒に戻る。キーのない古いファイルは、履歴なし(`history_since`は`null`)で読み、知らない項目・範囲外の値は拒否する。読み書きは`history_log.py`に閉じ込める(データの持ち方は将来変わりうる)キーのない古いファイルは 1 として読み、このアプリより新しい`version`は読込を拒否する。メンバー・セクション・カテゴリ・イベントは安定した`id`を持ち、担当者はファイルではメンバーの`id`で指す
- ファイル形式を変えるときは、キーのない古いファイルを既定値で読み(移行を要らなくする)、不正な値は読込を拒否する
- 保存は一時ファイル経由とし、新規保存は同名のファイルを上書きしない
- 実装の経緯と設計判断は`docs/superpowers/specs/`、モジュール構成とファイル形式の注意は`docs/development.md`を参照すること
- 文字の入力欄(`ui.input`・`ui.textarea`)は、macOS の WebView の自動修正(英字の先頭の大文字補正・綴りの自動修正・スペルチェック)を止める(`autocapitalize=off autocorrect=off spellcheck=false`を`MainView.build`で既定の props に入れる。`views.quiet_text_inputs`。メモの編集欄〔`ui.editor`〕は対象外)
