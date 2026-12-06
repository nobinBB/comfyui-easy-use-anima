# easy-use-anima

Anima専用のモデル／CLIP／VAE Loader、EasyKSamplerラッパー、画像メタデータ保存ノード、動的な複数テキスト入力ノード、倍率指定VAE latentアップスケールを提供するComfyUI拡張です。

[English README](README.md) | 日本語

ワークフローの簡単な操作説明：[左右クロップと直線／破線の設定](workflows/README_左右クロップと境界線.md)


### 必要環境

- Animaへネイティブ対応した新しいComfyUI
- 任意: [ComfyUI-Easy-Use](https://github.com/yolain/ComfyUI-Easy-Use)。未導入の場合はComfyUI標準サンプリングへ自動的に切り替わります。
- **PC: Schedule LoRAs Plus**は処理を内蔵しているため、Prompt Control拡張の導入は不要です。
- Pythonパッケージ `piexif`・`lark>=1.1.9`・`numpy`・`PyYAML`。ALL-FullもImpact Pack拡張なしで使用できます。
- Anima diffusion model、対応テキストエンコーダ、16チャンネルQwen Image VAE

モデルファイルは同梱せず、自動ダウンロードも行いません。

### ComfyUI Nodes 2.0

0.17.1では、EasyKSampler (Full) - Animaの数値・sampler・schedulerなどの変更を、Nodes 2.0が使うwidget callback経路でも受け取ります。表示切替時にはComfyUIの共有widget状態へ再接続し、別の値キャッシュや保存処理の上書きは追加しません。この修正はJavaScriptのみのため、反映にはブラウザ画面の再読み込みが必要です。ComfyUI本体の再起動やノードの作り直しは不要です。

従来のコンボ表示制御が独自のgetter/setterへ値を保持すると、ワークフロー復元後も共有状態だけが初期値になる場合がありました。Samplerでは表示制御の副作用を保持しながら、値の読み書きと復元先をComfyUIの共有状態へ統一します。以前の保存時点ですでに失われた値は自動復元できないため、画面再読み込み後に一度選び直してください。

0.16.5では、EasyLoaderのresolution・カスタム幅／高さ・checkpoint・batch_sizeについて、通常表示の変更通知に加えてwidgetのcallbackでも値を同期します。`onWidgetChanged`を呼ばないNodes 2.0の変更経路に対応し、ワークフローの保存には引き続きComfyUI標準処理を使います。

バージョン0.16.0以降は、Vueベースの**Nodes 2.0**と従来のLiteGraph表示の両方に対応します。動的な表示切り替えと配置にはComfyUI共通のwidget状態を使います。0.16.4では、0.16.2／0.16.3で追加した値の別キャッシュと保存処理の上書きを撤去しました。これらが自動保存時にTEXTを消したり、数値を旧値へ戻す原因となっていました。現在の入力値はComfyUI標準の保存処理に渡し、表示方式からの変更イベントでは別widgetへの値の同期を続けます。

### インストール

1. ComfyUIをインストールまたは更新します。ComfyUI-Easy-Useは任意です。
2. このリポジトリを`ComfyUI/custom_nodes/easy-use-anima`へcloneまたはコピーします。
3. 未導入の場合は`piexif`をインストールします。

   ```bash
   pip install piexif
   ```

   Windows portable版:

   ```powershell
   python_embeded\python.exe -m pip install piexif
   ```

4. モデルを対応フォルダへ配置します。

   ```text
   ComfyUI/models/
   ├─ diffusion_models/your_anima_model.safetensors
   ├─ checkpoints/your_full_anima_checkpoint.safetensors  # 任意のoverride
   ├─ text_encoders/qwen_3_06b_base.safetensors
   └─ vae/qwen_image_vae.safetensors
   ```

5. ComfyUIを再起動します。

### ノード一覧

| ノード | カテゴリ | 用途 |
|---|---|---|
| **EasyLoader (Full) - Anima** | `EasyUse-Anima/Loaders` | Animaの分離構成、またはfull checkpointによるoverrideでモデル一式と空latentを読み込み、Easy-Use互換pipeを作成します。 |
| **EasyLoader (ALL-Full) - Anima** | `EasyUse-Anima/Loaders` | ワイルドカード・LoRAキャッシュ・負指定合流・CONDITIONING／STRING出力と完全なpipeを追加した別Loaderです。Impact Packは不要です。 |
| **EasyKSampler (Full) - Anima** | `EasyUse-Anima/Sampler` | Easy-UseがあればFull sampler、なければComfyUI標準samplerを使用し、モデルとsampler情報を出力します。 |
| **Anima Prompt Saver** | `EasyUse-Anima` | A1111形式の生成パラメータとAnimaモデル情報を画像へ保存します。 |
| **Anima Prompt Saver (Simple)** | `EasyUse-Anima` | モデル／VAEの選択とsteps・CFG・sampler・scheduler入力を省いた画像・プロンプト保存ノードです。 |
| **Dynamic Text Hub** | `EasyUse-Anima/Text` | 1～20個の複数行textboxを動的に表示し、改行または任意delimiterで結合し、`{a|b|c}`の候補選択を自動適用します。 |
| **PC: Schedule LoRAs Plus** | `EasyUse-Anima/Text` | 2段の複数行textboxをLoRAスケジュールへ渡し、上段の`loras_text`と下段だけの`under_text`を出力します。 |
| **Negative Wildcard Processor Plus** | `EasyUse-Anima/Text` | positive内の`<!text!>`だけをnegativeへ移し、LoRAを含むその他の山括弧タグを保持します。 |
| **Latent Upscale with VAE (By)** | `EasyUse-Anima/Latent` | latentをVAE decodeし、倍率でリサイズして再encodeする処理を1ノードで行います。 |
| **Torn Edge Lines / 破れ線ランダム生成** | `EasyUse-Anima/Image` | 位置・太さ・粗さ・seedを指定し、2本の破れ紙風ラインをIMAGEとMASKで生成します。 |

### EasyLoader (Full) - Anima

通常は次の3ファイルを独立して選択します。

- `model_name`: `models/diffusion_models`内のAnimaモデル
- `clip_name`: `models/text_encoders`内のAnima用Qwen3 0.6Bテキストエンコーダ
- `vae_name`: `models/vae`内の16チャンネルQwen Image VAE

ノード最上部の`checkPoint`では`models/checkpoints`内のAnima checkpointを任意選択できます。checkpoint選択時は、checkpoint側の構成を使うため`model_name`、`weight_dtype`、`clip_name`、`clip_device`、`vae_name`を非表示にします。非表示になった選択値は保持され、checkpointにCLIPまたはVAEがない場合の自動フォールバックとして使われます。SafetensorsヘッダーがAnima構造と一致するcheckpointだけを一覧表示します。

| 出力 | 型 | 内容 |
|---|---|---|
| `pipe` | `PIPE_LINE` | Easy-Use互換パイプライン |
| `model` | `MODEL` | 読み込んだAnima diffusion model |
| `vae` | `VAE` | 読み込んだQwen Image VAE |
| `clip` | `CLIP` | 読み込んだAnimaテキストエンコーダ |
| `latent` | `LATENT` | 選択解像度とbatch sizeの空latent |
| `model_name` | COMBO | Anima Prompt Saverへ接続するdiffusion modelまたはcheckpoint名 |
| `vae_name` | COMBO | 外部VAE名。checkpointモードでは`Baked VAE` |

解像度一覧はComfyUI-Easy-Useの`BASE_RESOLUTIONS`を読み込みます。取得できない場合は同一内容の31項目を使用します。

Animaとして認識されないmodel／CLIPはエラーで停止します。4チャンネルSD用VAEもサンプリング前に拒否します。Animaには16チャンネルQwen Image VAEが必要です。

model／checkpoint COMBOの判定はフォルダ名・ファイル名に依存しません。Safetensorsのヘッダーだけを読み、Anima固有の構造キーを持つファイルを表示します。そのため、名前を変更したファイルや`diffusion_models`／`checkpoints`配下の任意のサブフォルダでも使用できます。Safetensors以外の形式と、ヘッダーから構造を判定できないファイルは表示しません。二重の安全対策として、実行時にもMODEL／CLIP／VAEを検証します。

#### プロンプトconditioning

このLoaderにはpositive／negativeプロンプト入力欄と出力スロットがありません。`PIPE_LINE`内の`positive`／`negative`は`None`です。

`clip`を任意のAnima対応テキストエンコードノードへ接続し、その`CONDITIONING`出力を **EasyKSampler (Full) - Anima** のoptional `positive`／`negative`へ接続してください。

### EasyLoader (ALL-Full) - Anima

0.19.0で追加した別ノードです（内部ID: `easy animaAllFullLoader`）。元のFull Loaderは変更しません。モデル／checkpoint／CLIP／VAE／解像度の選択と既存9出力を引き継ぎ、以下の4出力を追加します。

| 出力 | 型 | 内容 |
|---|---|---|
| `positive` | CONDITIONING | ワイルドカード展開後、LoRA適用済みCLIPでエンコード。LoRA構文自体はエンコードしません。 |
| `negative` | CONDITIONING | 入力negativeと、展開済みpositiveから移動した`<!text!>`の内容を同じCLIPでエンコード。 |
| `positive_text` | STRING | 展開・負指定移動後のpositive。ImpactWildcardEncodeのpopulated textと同様、LoRA構文は残します。 |
| `negative_text` | STRING | 合流後のnegative文章。 |

`positive`にワイルドカードや`<lora:名前:MODEL強度:CLIP強度>`を、`negative`に通常のネガティブプロンプトを入力します。`wildcard_seed`は展開専用で、Samplerの生成seedは上書きしません。TXT／YAMLの`__名前__`、`{a|b}`、重み付き／複数選択、positiveの`BREAK`連結は、導入済みImpact Pack 8.30の構文関数を取り込んで処理します。Impact Pack拡張は不要です。処理の内蔵であり、Impact別ノードのpopulate／fixed／reproduce編集UIを複製するものではありません。negative入力そのものはワイルドカード展開せず、positive内のワイルドカードから出た`<!…!>`は展開後に移動します。

`wildcard_directory`（詳細設定）には任意の絶対パスを1行1フォルダで指定できます。相対パスはComfyUI基準です。空欄なら本拡張の`wildcards/`、ComfyUIの`wildcards/`、登録済みwildcardフォルダ、既存Impact Packのwildcards／custom_wildcards／設定された保存先をファイルとして読みます。Impactはimportせず、Animaという固定フォルダ名も不要です。モデルやワイルドカード集は自動ダウンロードしません。LBW／LOADER指定は元と同様に対応ローダーが別途必要で、自動導入はしません。Inspire未導入のLBW指定は警告して通常の強度へフォールバックします。

pipeと個別出力は同じLoRA適用済みMODEL／CLIP・positive／negative CONDITIONINGを参照します。展開後文章は`pipe.loader_settings.positive`／`.negative`にも格納し、展開前入力とwildcard seedも記録します。`pipe`をEasyKSampler (Full) - Animaへ接続するか、個別出力を使用してください。文章の保存にはSTRING出力を接続できます。

キャッシュはノードごとのメモリ内です。モデル等の選択が同じならベースを再利用し、元MODEL／CLIP・LoRAの順序・強度・ファイル更新状態が同じなら直近の適用済みペアを再利用します。文章やwildcard seedだけの変更でLoRAを読み直しません。強度・順序・ベース変更時は、前回結果へ重ねず未適用ベースから処理します。ファイルごとのローダーは最大16件保持し、LoRAファイル差し替え時は無効化します。モデル・使用LoRA・ワイルドカードの更新状態はComfyUIの変更判定にも含めます。ワイルドカード用ライブラリの保持上限は4件です。再起動やノード作り直しでキャッシュは消え、ディスクキャッシュは作りません。

新しいPythonノードを登録するためComfyUI本体を再起動し、新ノードのcheckpoint／カスタム解像度表示を扱うJSを読み込むためブラウザを再読み込みしてください。追加するのは**EasyLoader (ALL-Full) - Anima**です。既存Fullノードの削除・置換は不要です。CPUテストの範囲は構文一致・キャッシュ・pipe出力であり、実画像生成と実ブラウザ表示は別の確認段階です。

### EasyKSampler (Full) - Anima

ComfyUI-Easy-Useがある場合は、本家の **EasyKSampler (Full)** へ処理を委譲して本家の動作とoptional入力を維持します。Easy-Useがない場合は、ComfyUI標準の`common_ksampler`、VAE decode、Preview Image、Save Imageへ自動的に切り替わります。

次の3点を追加しています。

1. optional `model`で差し替えた実使用モデルを`pipe["model"]`と`model`出力へ反映します。本家では元pipeのモデルが出力へ残る場合があります。
2. `sampler_name`と`scheduler`をCOMBO型で出力し、**Anima Prompt Saver**へ接続できます。
3. `steps`と`cfg`を`seed`の直前に出力し、メタデータ用に直接接続できます。

COMBO一覧は標準`KSampler`から動的に取得するため、別の拡張機能が登録したsampler／schedulerも反映されます。

単独モードでは、主要なFull sampler入力、model／conditioning／latentのoverride、img2img用VAE encode、tiled VAE decode、Hide／Preview／Save出力を使用できます。XY Plot、Layer Diffusion、Easy-Use専用schedulerなどはComfyUI-Easy-Use導入時のみ利用できます。

バージョン0.16.1から、このSamplerは`OUTPUT_NODE`として登録しません。Lazy switchで1本だけ選択している場合に、すべての **EasyKSampler (Full) - Anima** が独立実行されることを防ぎます。選択後の経路を **Preview Image** や **Save Image** など、後段の出力ノードへ接続してください。内蔵`image_output`のPreview／Save設定は残していますが、使用されていないSamplerを単独の実行起点にはしません。後段のノードで保存する場合は、内蔵表示・保存の重複を避けるため`image_output = Hide`を使用してください。

### Dynamic Text Hub

ノード下部の矢印付き個数欄で、1～20個のテキスト入力欄を選択します。個数を変えると、複数行入力欄と対応する個別出力スロットが同時に増減します。

- `mode = line_by_line`: 使用中の入力を1欄ずつ改行して結合。`delimiter`は非表示になり使用しません
- `mode = join_with_delimiter`: 指定した`delimiter`を間に入れて横並びに結合
- 選択グループは自動適用：`{red hair|green eyes|black dress}`があると、実行ごとに候補から1つをランダム選択します。どちらのmodeでも動作し、同じ選択結果を`text_all`と個別の`text_n`へ反映します。`|`を含まない波括弧は変更しません
- `clean_whitespace`: 有効にすると、各入力の前後空白を削除し、連続する空白・タブ・改行を1個の半角スペースへ整理
- `text_all`: 選択したmodeで使用中の入力を結合した`STRING`
- `text_1`～`text_20`: 各入力欄の個別`STRING`出力。使用中のスロットだけを表示

空白整理は各個別出力にも適用されます。個数を減らしたときは、非表示になる出力の接続を自動的に解除します。再び増やすと、対応する空欄または入力済みの内容を復元します。

### PC: Schedule LoRAs Plus

0.18.0から[ComfyUI Prompt Control](https://github.com/asagi4/comfyui-prompt-control)の **PC: Schedule LoRAs** の構文解析・LoRAスケジュール処理を内蔵しています。互換性の基準は導入済みの2.1.2版です。Prompt Control拡張の導入は不要で、導入済みでも外部ノード登録を参照しません。`model`と`clip`を接続し、`text_1`と`text_2`へプロンプト／LoRAスケジュールを書きます。空でない欄を改行で結合し、内蔵処理へそのまま渡します。通常LoRAはComfyUI標準の`LoraLoader`、途中切替は標準のLoRA／Hook／keyframeノードへ展開します。これらを含む新しいComfyUIと`lark>=1.1.9`が必要です。別の利用者向けノードは追加登録しません。

スケジュール適用後の`model`、`clip`に続いて、上段textboxの内容を`loras_text`、下段textboxの内容だけを`under_text`として出力します。`under_text`に上段は追加しません。0.17.3から両テキスト出力で`#`を含む行全体を除外します。行途中の`#`も対象で、それ以外の文字・空白・改行は保持します。除外はテキスト出力だけに適用し、LoRAスケジュール処理へ渡す内容は変更しません。0.18.0でもノードID・入力・出力順・rawLinkでのグラフ展開・上下2段を使うスケジュール処理と個別テキスト出力を維持します。依存関係は`pip install -r requirements.txt`で導入できます（portable版は`python_embeded\python.exe -m pip install -r ComfyUI\custom_nodes\comfyui-easy-use-anima\requirements.txt`）。更新後は起動中のPython定義を内蔵スケジューラーへ置き換えるためComfyUI本体の再起動が必要です。ノードの作り直しは不要で、今回JS変更によるブラウザ再読み込みは必要ありません。

### Negative Wildcard Processor Plus

positiveとnegativeの`STRING`を接続します。positive内で`<!`と`!>`に囲まれた内容だけを`text_positive`から取り除き、`text_negative`の末尾へ移動します。複数ブロックと、改行を含むブロックにも対応します。

元の **Negative Wildcard Processor** と異なり、`<lora:...>`を削除しません。完全な`<!text!>`だけを解釈し、LoRA、embeddingなどその他すべての山括弧タグは変更せず通過させます。

### Latent Upscale with VAE (By)

`LatentUpscaleWithVAE.json`で使用していた画像サイズ取得、幅・高さの倍率計算、`LatentUpscaleWithVAE`を1ノードへまとめたものです。

1. 元の`LATENT`と、そのlatentに使用するVAEを接続します。
2. `scale_by`へ倍率（例: `1.25`）を指定します。
3. `lanczos`または`bislerp`を選択します。初期値の`lanczos`は参照ワークフローと同じです。
4. `bislerp`時は`bislerp_ratio`を`0.00～1.00`、`0.01`刻みで調整します。`0.00`はLanczosのみ、`1.00`はbislerpのみ、中間値は両方の結果を混合します。Lanczos時はこの入力欄を非表示にします。

互換性目的の古い補間方式は意図的に除外しています。内部でlatentをdecodeし、画像サイズを取得してComfyUI標準`common_upscale`で拡大し、VAEで`LATENT`へ再encodeします。画像サイズ入力、Mathノード、RES4LYF、ComfyUI-Easy-Useは不要です。

### Anima Prompt Saver

[ComfyUI Prompt Reader Node](https://github.com/receyuki/comfyui-prompt-reader-node)の`SD Prompt Saver`をAnima向けに変更したノードです。

- `diffusion_models`とAnima判定済み`checkpoints`からモデル名とハッシュを取得
- checkpoint内蔵VAEは`Baked VAE`として扱い、存在しない外部VAE情報を保存しない
- 標準`KSampler`と同じsampler／scheduler一覧を使用
- A1111形式の`parameters`を保存
- PNGへworkflow情報、JPEG／WebPへEXIFコメントを保存
- リソースハッシュと任意のメタデータtxtに対応
- `%date`、`%time`、`%seed`、`%steps`、`%cfg`、`%width`、`%height`、`%model`、`%sampler`、`%scheduler`、`%counter`などの変数に対応

Loaderの`model_name`／`vae_name`をSaverの同名入力へ接続します。Samplerの`image`、`steps`、`cfg`、`seed`、`sampler_name`、`scheduler`も接続します。保存したい場合は`width`、`height`、プロンプト文字列も設定または接続してください。

### Anima Prompt Saver (Simple)

0.17.0で追加した別ノードです。`images`を接続し、`positive`・`negative`・`seed`を設定または接続します。ファイル名・保存先・画像形式は従来版と同様です。`width`／`height`は初期値`0`で画像の実寸を記録します。

`model_name`・`vae_name`・`steps`・`cfg`・`sampler_name`・`scheduler`の入力はなく、モデル／VAEの一覧取得やハッシュ計算も行いません。そのため、このノードに残った削除済みモデル／VAEの選択値による入力検証エラーを避けられます。これらの項目は生成パラメータ文字列にも保存しません。PNGのワークフロー情報は保持するため、他ノードのモデル名やサンプラー設定は埋め込んだworkflow内に残る場合があります。従来の **Anima Prompt Saver** も引き続き使用できます。

### 推奨ワークフロー

```text
EasyLoader (Full) - Anima
  ├─ pipe ────────────────────────────────> EasyKSampler (Full) - Anima: pipe
  ├─ clip ─> positive text encoder ───────> EasyKSampler (Full) - Anima: positive
  ├─ clip ─> negative text encoder ───────> EasyKSampler (Full) - Anima: negative
  ├─ model_name ──────────────────────────> Anima Prompt Saver: model_name
  └─ vae_name ────────────────────────────> Anima Prompt Saver: vae_name

EasyKSampler (Full) - Anima
  ├─ image ───────────────────────────────> Anima Prompt Saver: images
  ├─ steps ───────────────────────────────> Anima Prompt Saver: steps
  ├─ cfg ─────────────────────────────────> Anima Prompt Saver: cfg
  ├─ seed ────────────────────────────────> Anima Prompt Saver: seed
  ├─ sampler_name ────────────────────────> Anima Prompt Saver: sampler_name
  └─ scheduler ───────────────────────────> Anima Prompt Saver: scheduler
```

### 元ノードとの違い

#### EasyLoader (Full)との違い

- 通常は`diffusion_models`、`text_encoders`、`vae`から分離構成を読み込み
- Anima構造を確認済みのcheckpointでMODELと内蔵componentをoverrideし、不足するCLIP／VAEは分離選択へフォールバック
- 汎用component override入力、`clip_skip`、A1111プロンプト重み解釈を不使用
- LoRA stack入力とLoader内蔵LoRA読み込みを不使用
- positive／negativeプロンプト欄とconditioning出力を不使用
- `model_name`／`vae_name` COMBO出力を追加
- 非Anima構成と非互換SD VAEを実行前に拒否

#### EasyKSampler (Full)との違い

- model override使用時に正しいモデルを出力pipeへ反映
- `steps`／`cfg`を`seed`の直前に出力
- `sampler_name`／`scheduler` COMBO出力を追加

#### SD Prompt Saverとの違い

- モデル一覧とハッシュに`diffusion_models`とAnima判定済み`checkpoints`を使用
- ノード名を **Anima Prompt Saver**へ変更
- Anima／Easy-Useワークフロー向けに同梱
- A1111形式メタデータ、画像形式、ファイル名変数、workflow埋め込み、リソースハッシュは維持

### 旧easy-use-animaからの更新

旧ウィジェット位置の誤適用を防ぐため、Loaderの内部IDは`easy animaLoaderV2`です。

更新後はComfyUIを再起動し、保存済みワークフローの旧Loaderを削除して **EasyLoader (Full) - Anima** を追加し直してください。conditioningも外部テキストエンコードノード経由で再接続します。

バージョン0.7.0ではSamplerの`seed`出力より前に`steps`と`cfg`を追加しています。古い出力番号が残らないように **EasyKSampler (Full) - Anima** も削除して追加し直し、`steps`、`cfg`、`seed`、`sampler_name`、`scheduler`を再接続してください。

### クレジットとライセンス

本プロジェクト全体は **GPL-3.0-only** で配布します。

- [ComfyUI-Easy-Use](https://github.com/yolain/ComfyUI-Easy-Use) — GPL-3.0。Loader／pipe設計とFull sampler連携のベースです。
- [ComfyUI Impact Pack](https://github.com/ltdrdata/ComfyUI-Impact-Pack) — GPL-3.0。ALL-Fullの内蔵ワイルドカード構文は導入済み8.30版から取り込んでいます。元のライセンス・ソースハッシュ・変更内容は`_vendor_impact/`に保存しています。
- [ComfyUI Prompt Reader Node](https://github.com/receyuki/comfyui-prompt-reader-node) — MIT、Copyright © 2023 Rhys Yang。Anima Prompt Saverは同プロジェクトの`SD Prompt Saver`をベースにしています。
- [ComfyUI Prompt Control](https://github.com/asagi4/comfyui-prompt-control) — GPL-3.0（MITではありません）。PC: Schedule LoRAs Plus用に構文解析・LoRAスケジュール処理を内蔵しています。取り込み元・ハッシュ・変更内容は`_vendor_prompt_control/NOTICE`、元のライセンスは`_vendor_prompt_control/LICENSE`に記載しています。

MIT由来部分は著作権表示とライセンス表示を保持したうえでGPLプロジェクトへ組み込んでいます。[LICENSE](LICENSE)と[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)を確認してください。

モデルファイルには本リポジトリのライセンスは適用されません。使用・再配布前に各モデルのライセンスを確認してください。本拡張は独立したコミュニティプロジェクトであり、参照元の公式拡張ではありません。
