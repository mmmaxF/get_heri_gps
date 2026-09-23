# capture-agent

Dockerの外（ホストOS）でSDIキャプチャ機器の音声をPCM化し、
TCP Socketで`gps-receiver`コンテナへ連続送信するエージェントです。
Pythonの外部パッケージは不要です。

## データの流れ

```text
SDIキャプチャ機器
  -> arecord等のキャプチャコマンド
  -> S16_LE / 48kHz / interleaved raw PCM
  -> capture-agent
  -> TCP :9010
  -> gps-receiver
```

これはHTTP APIではなく、連続したバイナリ音声に向くTCP Socket通信です。
接続直後に1行のJSONヘッダーを送り、その後はraw PCMだけを送ります。

## 制御APIを起動

```bash
cd /path/to/get_heri_gps/capture_agent
python3 service_control.py install  # 初回のみ
./start.sh
```

`capture-agent`自身は画面を提供しません。設定と開始・停止は、Docker側の
GPS受信UIに統合されています。

```text
http://<ホストのIPアドレス>:8010/
```

GPS受信UIで音声入力デバイス、入力チャンネル数、GPS音声チャンネル、送信先を
設定できます。入力チャンネル数の初期値は4ch、GPS音声チャンネルの
初期値はCH4です。「送信開始」を押すとPCMのキャプチャと送信が始まります。

同一ホスト上のDockerへ送る場合は送信先を`127.0.0.1:9010`にします。
別マシンへ送る場合はDockerホストのIPアドレスを指定します。

UIを使わず従来どおり実行する場合は、次のようにします。

```bash
./start.sh --headless
./start.sh --headless --list-devices
./start.sh --headless --check
```

## AJAなど別のキャプチャ方法

キャプチャ方法は`CAPTURE_COMMAND`で差し替えられます。コマンドは音声を
`S16_LE`、48kHz、設定したチャンネル数のinterleaved raw PCMとして
標準出力へ出してください。

```env
CAPTURE_COMMAND=任意のキャプチャコマンド
```

コマンドの音声形式と`SAMPLE_RATE`、`SAMPLE_FORMAT`、`INPUT_CHANNELS`が
一致している必要があります。

## 送信ヘッダー

接続ごとに次の形式のJSONと改行を送ります。

```json
{
  "protocol": "heri-pcm",
  "version": 1,
  "sample_rate": 48000,
  "sample_format": "S16_LE",
  "channels": 4,
  "gps_channel": 4,
  "agent_name": "sdi-capture-01"
}
```

`gps-receiver`は、このヘッダーのチャンネル数とGPSチャンネルに従って
受信PCMから対象チャンネルを抽出します。

## systemdによる起動管理

初回はホストのログインユーザーでサービスを登録します（sudo不要）。

```bash
python3 capture_agent/service_control.py install
./capture_agent/start.sh
```

通常の `./start.sh` も同じユーザーサービスを開始します。既に動いている
制御APIは再起動しません。コード変更の反映時は次を実行してください。

```bash
python3 capture_agent/service_control.py restart
journalctl --user -u get-heri-gps-capture-agent.service -n 100
```

テンプレートは `systemd/get-heri-gps-capture-agent.service.in`。
installは現在のチェックアウトの絶対パスを展開し、ユーザーのsystemd設定に
登録します。変更前のサービス設定は `.service.bak` に保存します。
別チェックアウトのサービスを同時運用する用途は対象外です。

画面で指定した送信状態は `run/requested-state.json` に保存します。
サービスの再起動・異常終了からの復旧後はこの状態に戻ります。
初回は送信停止。画面で停止すると次回も停止、サービスの停止では保存状態を
変更しません。ユーザーサービスがログアウト後も動くか・OS起動時から動くかは
ホストのユーザーサービス/linger設定に依存します。

`run/control.lock` は制御APIの二重起動、`run/capture.lock` は
headlessを含む送信の二重起動を防ぎます。動作中にこれらのファイルを削除しないでください。
従来の `run/control-api.pid` は使用しません。状態・ログはsystemdで確認します。
`restart_control.py --log ...` は互換用で、ログ引数はjournalに置き換わります。

停止は `python3 capture_agent/service_control.py stop`。
`docker compose down` だけではホストのサービスは停止しません。

旧構成からの移行では、旧サービスを停止し、このチェックアウトの旧制御API・
送信エージェント・キャプチャ子プロセスを整理してから新サービスを起動してください。
旧APIの「停止中」表示だけで移行前の送信状態を判断しないでください。

検証: `python3 -m unittest discover -s capture_agent -p 'test_lifecycle.py' -v`
（テスト用ディレクトリと疑似入力を使い、実機には接続しません。）
