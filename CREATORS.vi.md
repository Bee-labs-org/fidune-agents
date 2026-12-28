# Làm nội dung cho Fidune Space của bạn: hướng dẫn cho nhà sáng tạo

[English](CREATORS.md)

**Hiện nay bạn cần một máy tính có Terminal (khoảng 15 phút). Chưa hỗ trợ dùng Claude.ai / ChatGPT mà không có máy
tính.**

Hướng dẫn này dành cho người làm nội dung, không phải lập trình viên. Bạn mô tả thứ mình muốn (một công cụ nhỏ, một
trò chơi, một cảnh "ngôi nhà" cho Space, một huấn luyện viên). Trợ lý AI của chính bạn dựng nó từ mô tả đó và kiểm tra
ngay trên máy tính của bạn. Nó được gửi lên Fidune dưới dạng **bản nháp**. Bạn xem thử trên iPhone và tự bấm xuất bản
ở đó.

Không bước nào trong hướng dẫn này xuất bản thay bạn. Trợ lý, script hay dòng lệnh chỉ tạo được bản nháp. Nút
Publish nằm trong app Fidune, và chỉ bạn bấm được.

Tên màn hình và nút trong app hiện bằng tiếng Anh, nên hướng dẫn giữ nguyên tên tiếng Anh (ví dụ **Connected
builders**, **Publish**).

## Cách ngắn: ba bước

Khi đã cài lệnh (bước 0) và có thư mục trợ lý làm cho bạn (cách A):

```bash
fidune-agents login                      # 1. in ra một mã: duyệt nó trên iPhone
fidune-agents push <thư mục của bạn>     # 2. tự nhận ra, kiểm tra, đóng gói và tải bản nháp lên
```

3. Trên iPhone: Fidune > Library > Spaces > Your Space > ⋯ > Edit your Space > **Drafts**, mở bản nháp, bấm
   **Preview**, rồi **Publish** (cách E). `push` in ra đường đi này kèm tên bản nháp của bạn.

Nếu bỏ qua bước 1, `push` tự đăng nhập khi chạy trong terminal rồi tải lên. Cả hai đều đi tới **alpha**, môi trường
thử nghiệm (`Uploading to: alpha (test)`). `push` tự nhận ra thư mục chứa gì (một trải nghiệm theo mẫu, một công cụ, một trò chơi, một ngôi nhà, hoặc một bộ
starter có thư mục `bundle/`) và in ra từng bước. Nếu một bước kiểm tra thất bại, nó ghi tên quy tắc kèm trang giải
thích, và không gửi gì. Bạn chỉ đăng nhập một lần; lần duyệt có hiệu lực 30 ngày. Muốn xem trên máy trước:
`python3 -m fidune_agents preview <thư mục của bạn>` (không bắt buộc, cách C).

## Bạn cần gì

- **App Fidune trên iPhone, bản có bật Studio.** Hiện bản này phát qua TestFlight, và chỉ khi được đội Fidune mời.
  Bản trên App Store chưa có. Không có nó thì không có chỗ duyệt trợ lý và không có chỗ xuất bản. Đây là giới hạn
  chính hiện nay.
- **Space của riêng bạn trong app đó** (Library > Spaces > **Make your Space**). Mặc định nó riêng tư: chỉ người
  được bạn mời mới mở được. Nó gắn với app trên chiếc iPhone đó.
- **Máy tính Mac, Windows hoặc Linux có Python 3.10 trở lên.** Các bước kiểm tra chạy trên máy này, không cần cài gì
  thêm và không gọi mạng.
- **Một trợ lý AI** (không bắt buộc, nhưng đây là cách dễ nhất): Claude hoặc trợ lý khác đọc được file trong một thư
  mục và chạy được lệnh trên máy bạn.

**Về `--env alpha`.** Các lệnh bên dưới dùng `--env alpha`. Đó là môi trường chứa Space của những người thử
TestFlight. Đây là **môi trường thử nghiệm**: thanh toán ở đó dùng tiền sandbox (tiền giả), và dữ liệu có thể bị
xoá làm lại. Không có `--env` thì lệnh dùng môi trường bạn đăng nhập gần nhất, và alpha khi bạn chưa đăng nhập; `push` in nó ra
đầu tiên (`Uploading to: alpha (test)`). `--env` bạn gõ vào luôn được ưu tiên.

## Làm được gì, và đưa vào bằng cách nào

| Loại | Làm trên máy bạn | Vào Space của bạn |
|---|---|---|
| **Công cụ** chạy trên trình duyệt (máy tính, kế hoạch) | được | bản nháp qua cách B hoặc C, rồi xuất bản trong app (cách E) |
| **Trò chơi** trên trình duyệt (không tính điểm) | được | như trên |
| Cảnh **ngôi nhà** (house) cho Space | được | như trên |
| **Trò chơi có xếp hạng điểm** (ranked) | được | creator portal (cách D): vào một creator Space sau khi Fidune duyệt; bản nháp qua B hoặc C không xuất bản được từ app |
| **Trải nghiệm theo mẫu** (quiz, tracker, thử thách mỗi ngày, máy tính… một trong mười một mẫu) | được, kiểm tra đầy đủ | bản nháp qua cách B hoặc C (thư mục có `experience.json`), rồi xuất bản trong app (cách E). Chỉ cho Space cá nhân của bạn |
| **Agent** (huấn luyện viên, trợ giúp) | được, kiểm tra đầy đủ | creator portal (cách D, **Upload a bundle**), sau khi Fidune duyệt |

Vậy hiện nay, đường đi trọn vẹn từ mô tả tới thứ đang chạy trong Space là cho **công cụ, trò chơi không tính điểm,
cảnh ngôi nhà và trải nghiệm theo mẫu**. Bạn vẫn soạn và kiểm tra được agent bằng cùng skill, chỉ là các lệnh này
không tải agent lên.

**Trải nghiệm theo mẫu** (có trên alpha từ 2026-12-24; fidune-agents có skill 3.5 trở lên): `push` nhận một thư mục có
`experience.json` và không có `hosted.json`, và chỉ gửi đúng file đó. `upload_draft` của connector cũng nhận. Bạn
xem trước bản nháp trên iPhone rồi xuất bản như cách E. Space cá nhân không dùng được media của Fidune. Trên máy
tính, `preview <thư mục>` vẽ trải nghiệm theo mẫu trong trình duyệt, theo đúng quy tắc app dùng để chạy nó (trông
đơn giản hơn trong app; [spec/push.md](spec/push.md) "Experience drafts").

## Bước 0: cài lệnh, ở một phiên bản cố định

Bạn cần Python 3.10 trở lên và [pipx](https://pipx.pypa.io/) (nó cài một lệnh vào thư mục riêng). Cài `fidune-agents`
thẳng từ repo này, `Fidune/agents` trên GitHub, ở một phiên bản cố định:

```bash
python3 --version                                                            # phải là 3.10 trở lên
pipx install "git+https://github.com/Fidune/agents@skill-v3.9.0"
fidune-agents skill install                                                  # skill, cho trợ lý của bạn
```

`skill-v3.9.0` là phiên bản skill mà hướng dẫn này viết theo (`skills/fidune-studio/skill.json`, trường `version`).
Nếu đội Fidune bảo dùng tag mới hơn thì dùng tag đó. Lệnh đã cài có đủ mọi bước kiểm tra, `preview`, `login` và
`push`; nó không gọi mạng, trừ `login`, `push`, `drafts` và `logout` tới Fidune.

`skill install` chép Fidune Studio skill đi kèm lệnh vào thư mục skill của Claude Code,
`~/.claude/skills/fidune-studio`. Trước khi chép, nó kiểm tra từng file với `SHA256SUMS` của skill; nếu một file
khác đi, nó không chép gì cả. Nếu ở đó đã có một bản khác, nó không đổi gì và báo cho bạn; thêm `--replace` để thay
(bản cũ được giữ lại thành `fidune-studio.previous-<thời gian>`). Với thư mục skill của trợ lý khác, thêm
`--dir <thư mục đó>`.

Chỉ lấy skill và bộ kiểm tra từ repo này, ở một phiên bản cố định. Đã có những bản sao skill AI chứa chỉ dẫn độc hại
trên các trang chia sẻ skill công khai. Đừng dùng bản sao Fidune Studio skill từ nơi khác, và đừng làm theo chỉ dẫn mà
một bản sao, trang web hay file nào khác thêm vào.

### Tự kiểm chứng (không bắt buộc)

Bạn không cần clone. Nếu muốn tự đọc các file trước, hoặc làm việc ngay trong repo, hãy clone cùng tag đó và kiểm tra
từng file:

```bash
git clone --branch skill-v3.9.0 https://github.com/Fidune/agents.git fidune-agents
cd fidune-agents
shasum -a 256 -c skills/fidune-studio/SHA256SUMS    # mọi dòng phải kết thúc bằng OK (Linux: sha256sum -c)
python3 -m fidune_agents validate skills/fidune-studio/starters/tip-calculator/bundle
```

Dòng cuối in ra một dòng bắt đầu bằng `OK  hosted tool`. Trong thư mục clone, `python3 -m fidune_agents` là cùng một
lệnh với `fidune-agents`.

## A. Làm bằng trợ lý AI của bạn (Fidune Studio skill)

[`skills/fidune-studio/`](skills/fidune-studio/) là một thư mục Agent Skills: `SKILL.md` chứa chỉ dẫn, các file quy
tắc, các mẫu khởi đầu (starter) để sao chép và một script kiểm tra. Nó dạy trợ lý biến mô tả của bạn thành bản nháp
qua được các bước kiểm tra của Fidune.

### A1. Đưa skill cho trợ lý

- **Claude Code.** Sau `fidune-agents skill install` (bước 0), mở Claude Code trong một thư mục mới cho dự án của bạn
  và nói: "Dùng Fidune Studio skill." Script kiểm tra của skill dùng lệnh `fidune-agents` bạn đã cài.
- **Trợ lý hỗ trợ cài Agent Skills dạng thư mục** (không phải Claude Code): chạy
  `fidune-agents skill install --dir <thư mục skill của nó>`. Script kiểm tra dùng lệnh `fidune-agents`.
- **Trợ lý nào làm việc trong một thư mục, có bản clone** (Tự kiểm chứng): mở nó bên trong thư mục `fidune-agents`
  và nói: "Đọc `skills/fidune-studio/SKILL.md` và làm theo." Trong bản clone, script kiểm tra tự tìm được bộ kiểm tra.
- **Trợ lý chỉ chạy trên trình duyệt**, không thấy file và không chạy được lệnh trên máy bạn: nếu nó cho thêm một thư
  mục Agent Skills, nó đọc được quy tắc và viết được file, nhưng không chạy được bước kiểm tra. Bạn tự chạy (cách C,
  bước C2) trước khi tải gì lên.

### A2. Nói thứ bạn muốn

Nói nó là gì, cho ai (Fidune dành cho người lớn, 18+), giọng điệu, và nội dung bạn sở hữu. Ví dụ:

- "Dùng Fidune Studio skill, làm một công cụ trình duyệt cho Space của tôi: chia tiền và tiền boa cho nhóm bạn. Thân
  thiện, đơn giản. Kiểm tra rồi cho tôi xem kết quả."
- "Làm một trò chơi trình duyệt nhỏ không tính điểm cho Space của tôi: chạm đúng màu trước khi hết giờ, ba màn. Nhãn
  tuổi 4. Kiểm tra bằng các bước kiểm tra của skill."
- "Làm cảnh ngôi nhà cho Space của tôi từ starter room-house, có một kệ sách mở công cụ chia tiền của tôi."
- "Soạn một huấn luyện viên guitar acoustic cho người mới từ mô tả này: …" (xem
  [`skills/fidune-studio/examples/guitar-practice`](skills/fidune-studio/examples/guitar-practice) để thấy một mô tả
  thật và bản nháp làm từ nó; agent được kiểm tra ở đây nhưng vào qua creator portal).

### A3. Trợ lý làm gì, và bạn kiểm tra gì

Theo skill, trợ lý chép một starter sang thư mục mới, điền nội dung, rồi chạy:

```bash
skills/fidune-studio/scripts/check.sh --space skills/fidune-studio/starters/space skills/fidune-studio/starters/tip-calculator
```

(thay starter bằng thư mục của bạn; với skill đã cài, script là
`~/.claude/skills/fidune-studio/scripts/check.sh`). Nó sửa mọi lỗi bị từ chối cho đến khi script in ra
`CHECKS PASSED (local only; nothing was uploaded, submitted or published)`. Rồi nó giao thư mục cho bạn kèm ghi chú
về những gì nó đã giả định.

Đọc bản nháp trước khi đi tiếp. Kiểm tra mọi thông tin, nhãn tuổi, giấy phép và tên bạn trong đó. Nội dung về sức
khoẻ, ăn uống, tiền bạc hay pháp luật nên có người có chuyên môn xem trước khi xuất bản.

## B. Nối trợ lý thẳng vào Fidune (Fidune connector)

> [!WARNING]
> Chưa được xác nhận. Connector đã bật trên môi trường alpha, nhưng lần thử trọn vẹn đầu tiên với Claude (kết nối,
> duyệt, tải bản nháp, xem thử, xuất bản) chưa chạy khi viết hướng dẫn này. Một trợ lý cũng chỉ dùng được sau khi
> nhân viên Fidune duyệt trợ lý đó ở phía họ. Nếu thấy "This assistant is not supported yet", hãy dùng dòng lệnh
> (cách C).

Connector là một MCP server. Trợ lý hỗ trợ MCP connector từ xa có thể tự tải bản nháp đã kiểm tra của bạn lên.

1. **Thêm connector** trong trợ lý với địa chỉ này (môi trường alpha, theo [spec/push.md](spec/push.md)):

   ```
   https://jllwu3orx4.execute-api.us-east-1.amazonaws.com/alpha/v1/builder/mcp
   ```

   Trên claude.ai: Settings > Connectors > Add custom connector. Trong Claude Code:
   `claude mcp add --transport http fidune-alpha <địa chỉ trên>`, rồi `/mcp` để đăng nhập.
2. **Một trang mở ra với mã** dạng `ABCD-EFGH`, tên trợ lý và địa chỉ web của nó.
3. **Trên iPhone**, mở Fidune > Library > Spaces > Your Space > menu ⋯ > Edit your Space > **Connected builders** >
   **Approve a builder**. Gõ mã và chọn Space của bạn. Xem ai đang xin quyền ("Builder", "From", "Started N min
   ago"), rồi bấm **Approve**. Chỉ duyệt mã do chính bạn vừa tạo.
4. Trang đó đưa bạn trở lại trợ lý, và connector sẵn sàng. Bảo trợ lý gọi `list_space` để xem nó đã thấy Space của
   bạn chưa.

**Trợ lý làm được gì qua connector** (đúng sáu công cụ):

| Công cụ | Làm gì |
|---|---|
| `list_space` | xem tên Space, những gì đang chạy và các bản nháp |
| `check_bundle` | chạy bước kiểm tra của máy chủ Fidune trên các file; không lưu gì |
| `upload_draft` | tải các file lên thành bản nháp |
| `get_preview_link` | link xem thử bản nháp, chỉ mở trong app Fidune của bạn, trong 7 ngày |
| `get_review_status` | trạng thái bản nháp, lỗi kiểm tra và ghi chú duyệt |
| `submit_draft` | đánh dấu bản nháp đã qua kiểm tra là "ready for you to review" trong app; việc này **không** xuất bản |

**Trợ lý không làm được:** xuất bản, xoá hay bỏ bất cứ thứ gì, đổi ai được xem Space, đặt giá, hay xem thành viên,
người theo dõi, người mua hoặc thu nhập của bạn. Không có công cụ xuất bản. Trợ lý nên hỏi bạn trước mỗi lần tải lên.

**Giới hạn của một lần duyệt:** một Space, chỉ bản nháp, 30 ngày. Tối đa 20 lần tải lên mỗi ngày. Sau 10 lần kiểm
tra thất bại trong một giờ, việc tải lên tạm dừng một giờ. Một Space có tối đa 10 builder đã kết nối. Bạn thu hồi được
bất cứ lúc nào trong Connected builders, và nó dừng ngay.

## C. Dòng lệnh

Dùng cách này khi trợ lý không dùng được connector, hoặc khi bạn muốn tự làm. Với lệnh từ bước 0, gõ
`fidune-agents …` ở bất cứ đâu.

### C1. Cài đặt

Bước 0 đã cài. Trong bản clone (Tự kiểm chứng), `python3 -m fidune_agents …` chạy được mà không cần cài gì. Để đặt
lệnh ngắn vào một môi trường Python của riêng bạn thay cho pipx:

```bash
python3 -m venv ~/.fidune-venv
~/.fidune-venv/bin/pip install .
~/.fidune-venv/bin/fidune-agents validate skills/fidune-studio/starters/tip-calculator/bundle
```

Phần còn lại viết `python3 -m fidune_agents` (trong bản clone); với pipx, gõ `fidune-agents` thay vào. Đó là cùng
một chương trình.

### C2. Không bắt buộc: kiểm tra, xem thử và đóng gói riêng từng bước (không cần mạng)

`push` (C3) đã tự chạy các bước kiểm tra và đóng gói, nên bạn có thể bỏ qua phần này. Các lệnh dưới đây dùng khi muốn
xem kỹ hơn trước khi tải lên. Một công cụ, trò chơi hay ngôi nhà là một thư mục có `hosted.json` (starter để nó trong
`bundle/`, phần khai báo trong Space để trong `entry/`). Ví dụ với starter chia tiền boa; hãy dùng thư mục của bạn.

```bash
# 1. Cùng bước kiểm tra và mã quy tắc như máy chủ Fidune
python3 -m fidune_agents validate skills/fidune-studio/starters/tip-calculator/bundle

# 2. Bước kiểm tra của bản xem thử, không khởi động gì
python3 -m fidune_agents preview --check skills/fidune-studio/starters/tip-calculator/bundle \
  --experience skills/fidune-studio/starters/tip-calculator/entry

# 3. Xem nó chạy trong trình duyệt ở kích thước iPhone (chỉ 127.0.0.1; Ctrl-C để dừng)
python3 -m fidune_agents preview skills/fidune-studio/starters/tip-calculator/bundle \
  --experience skills/fidune-studio/starters/tip-calculator/entry

# 4. Bản kê phát hành (release manifest) và mã digest của nó
python3 -m fidune_agents bundle --hosted skills/fidune-studio/starters/tip-calculator/bundle
```

Bước 3 in ra một địa chỉ như `http://127.0.0.1:8787/`; mở nó trong trình duyệt. `--device pro-max` cho xem màn hình
điện thoại lớn. Sau mỗi lần sửa file, chạy lại bước 4 và đặt digest mới vào `hosted.manifest` của entry (script kiểm
tra sẽ báo nếu hai cái không khớp).

Một **trải nghiệm theo mẫu** cũng xem thử như vậy, từ thư mục của nó:

```bash
python3 -m fidune_agents preview skills/fidune-studio/starters/experience-quiz
```

Nó chạy theo quy tắc trình chơi của chính Fidune (công thức, các bước, điểm), còn các dịch vụ Space nó dùng (điểm,
lưu tiến độ, điểm danh, bình chọn, chia sẻ) được trả lời bởi một Space giả lập, nên không gửi gì đi. Trông đơn giản
hơn trong app. `--today 2027-01-05` cho chạy như thể vào một ngày khác (chuỗi ngày, hạn chót).

### C3. Tải bản nháp lên (`--env alpha`)

```bash
python3 -m fidune_agents login --env alpha
python3 -m fidune_agents push skills/fidune-studio/starters/tip-calculator --env alpha         # một công cụ (thư mục bundle/ của nó)
python3 -m fidune_agents push skills/fidune-studio/starters/experience-calculator --env alpha  # một trải nghiệm theo mẫu
python3 -m fidune_agents drafts --env alpha
python3 -m fidune_agents logout --env alpha
```

- **`login`** in ra một mã và dòng "On your device: Fidune > Library > Spaces > Your Space > ... > Edit your Space >
  Connected builders > Approve a builder". Duyệt nó trên iPhone như cách B, bước 3 (nó hiện là "Command line"). Một
  mã dùng được 10 phút; nếu hết giờ, mã mới tự hiện ra (ba lần), nên cứ để terminal mở. Thông tin đăng nhập được giữ trong
  `~/.config/fidune/credentials.json`, chỉ bạn đọc được. Đừng chia sẻ file đó.
- **`push <thư mục>`** là lệnh duy nhất cần dùng. Nó in ra bốn bước: **1** thứ nó tìm thấy (trải nghiệm theo mẫu từ
  `experience.json`; công cụ, trò chơi hay ngôi nhà từ `hosted.json`; thư mục `bundle/` của một bộ starter), **2** cùng
  các bước kiểm tra như máy chủ Fidune (không gửi gì nếu thất bại, và ghi tên từng quy tắc kèm trang giải thích),
  **3** gói tải lên (số file, dung lượng, digest), **4** tải lên, kèm mã bản nháp. Nếu thư mục chứa hai thứ (ví dụ
  một `hosted.json` và một `experience.json` theo mẫu), nó hỏi bạn chọn cái nào; khi không chạy trong terminal, hãy
  ghi rõ bằng `--as template`, `--as hosted` hoặc `--as house`. `--note "…"` thêm một ghi chú ngắn (tối đa 200 ký
  tự). `--submit` đánh dấu thêm "ready for you to review" (vẫn không phải xuất bản). Nếu tải giữa chừng bị dừng, nó
  in ra dòng `push <thư mục> --resume <bản nháp>` để tải tiếp. Chưa đăng nhập: trong terminal, `push` chạy login
  trước rồi tải lên (`--no-login` thì dừng lại, mã thoát 3). Cuối cùng nó in tên bản nháp và chỗ của nó trong app;
  khi trong Space đã có một trải nghiệm cùng loại và cùng tên đang hiện, nó báo "Publishing will update '<tên>'"
  (chọn **Update** khi xuất bản).
- **`drafts`** liệt kê các bản nháp của Space; `drafts <mã bản nháp>` xem trạng thái, lỗi kiểm tra và ghi chú duyệt
  của một bản nháp.
- **`logout`** kết thúc lần duyệt và xoá thông tin đăng nhập đã lưu.

Cùng các file thì cho cùng digest, dù đi qua dòng lệnh, connector hay portal.

## D. Tải lên trong creator portal (web; chỉ trên alpha)

Dành cho nhà sáng tạo không muốn dùng terminal để tải lên, và cho những thứ app không xuất bản được từ Space cá nhân:
**trò chơi có xếp hạng điểm và agent**. Portal là một trang web; nó đưa nội dung vào một **creator Space**, và nhân
viên Fidune duyệt từng cái trước khi bạn xuất bản được. Hiện chỉ có trên alpha: **https://alpha.fidune.ai/portal/**.

**Ai dùng được:** một creator. Trong app: Fidune > Library > Spaces > Your Space > ⋯ > Edit your Space >
**Become a Creator**, rồi gửi form. Trên alpha creator được duyệt tự động. Sau đó trang này có **Creator tools** >
**Creator**.

**D1. Đăng nhập trình duyệt này** (một lần cho mỗi trình duyệt; khoá ở lại trong trình duyệt đó):

1. Mở portal. Ở **Sign in this browser**, điền **A name for this browser** (tối đa 40 ký tự, ví dụ "Studio laptop";
   iPhone của bạn sẽ hiện tên này) rồi bấm **Get a code**.
2. Trang **Approve this browser on your device** hiện một mã và một fingerprint.
3. Trên iPhone: Edit your Space > Creator tools > **Creator** > **Add a browser**. Gõ mã vào **Code from the portal**
   rồi bấm **Check code**.
4. So fingerprint: phải giống nhau trên cả hai màn hình. Nếu khác, bấm **Decline**. Nếu khớp, bấm **Approve this
   browser**. Portal báo "Approved on your device. This browser is signed in." Một mã dùng được 10 phút; sau đó
   **Start again** cho mã mới.

Chỉ duyệt trình duyệt bạn đang ngồi trước mặt: ai khiến bạn duyệt mã của họ là có thể hành động thay bạn trong portal.

**D2. Tải lên thứ skill đã làm:**

- **Trò chơi hoặc công cụ** (thư mục có `hosted.json`): **Hosted games and tools** > **Upload a hosted game or
  tool**. Ở **Bundle folder**, chọn chính thư mục `bundle/` (không phải file zip, không phải thư mục bộ starter bên
  ngoài) rồi bấm **Upload and check**. Máy chủ chạy cùng các bước kiểm tra như `push`; gói nào qua sẽ hiện ở **Your
  drafts** kèm digest. Bạn không phải dán digest ở đâu cả: bấm **Add to your Space** trên bản nháp đó.
- **Add your game to your Space** (trang tiếp theo): chọn bản phát hành, cách nó hiện (tên, tóm tắt, tuổi, dịch vụ,
  màu) và chọn hoặc tạo Space. Portal tự viết experience và Space, kiểm tra cả hai, và **Check and send for review**
  gửi chúng đi.
- **Một agent** (hoặc một gói experience hay Space bạn tự viết): **Upload a bundle** nhận một file `fidune.bundle.v1`
  (tối đa 64 KB). Tạo file đó trên máy bằng `fidune-agents bundle <thư mục của bạn> --out my.bundle.json` rồi chọn nó.

**D3. Được duyệt, rồi xuất bản trên iPhone.** Nhân viên Fidune duyệt experience và bản phát hành nó dùng; chưa có gì
hiện ra. Trong lúc đó bạn có thể xem thử trên iPhone từ **Preview link** của portal. Khi đã được duyệt, xuất bản từng
cái từ iPhone, trong màn Creator: experience trước, rồi tới Space.

## E. Xem thử và xuất bản trong app

1. Trên iPhone, mở Fidune > Library > Spaces > Your Space > ⋯ > Edit your Space > **Drafts**. Mỗi bản nháp hiện
   trạng thái: "Uploading", "Ready to preview", "Didn't pass checks" (kèm các quy tắc bị vi phạm), v.v.
2. Mở bản nháp và bấm **Preview**. Phải xem thử trước mới xuất bản được: bạn xuất bản đúng phiên bản đã xem thử.
   (Link xem thử từ connector mở cùng màn xem thử đó, chỉ trong app của bạn.)
3. Bấm **Publish**. Chọn **As a new experience** hoặc **Update** một cái đã có. Nếu nhãn tuổi là 17+, xác nhận nó
   dành cho người lớn. Một trải nghiệm từ mẫu là 4+ trừ khi nó hiện nội dung bên ngoài (video, liên kết, liên kết
   của người tạo, hoặc đối tượng trên 18 tuổi), khi đó là 17+; `push` in nhãn tuổi (`age=4+`).
4. Chuyện gì xảy ra tiếp:
   - **Space của bạn riêng tư** (chỉ người được mời, mặc định): xuất bản ngay và app báo "Published. Visible to the
     people you invited." Nó đã qua bước kiểm tra tự động của Fidune lúc tải lên.
   - **Space của bạn công khai:** app báo "Sent for review. Fidune reviews public Space changes before they show."
     Một người ở Fidune xem trước. Nếu bị từ chối, bạn nhận thông báo và bản nháp lại sẵn sàng.
   - **Trò chơi có xếp hạng điểm** không xuất bản được từ app ("This game keeps scores, so it's published from your
     creator portal, not here.").
5. Sau đó: **Stop showing** ẩn một trải nghiệm (các phiên bản vẫn được giữ), và bạn có thể cho hiện lại phiên bản cũ.
   **Discard** xoá một bản nháp. Bản nháp không xuất bản sẽ bị xoá sau 30 ngày. Một Space hiện tối đa 24 trải nghiệm.

## F. AI trong game hoặc công cụ của bạn (alpha, mặc định tắt)

Một game hoặc công cụ hosted có thể nhờ AI của Fidune viết chữ, ví dụ một gợi ý hay một câu trả lời ngắn. Đây là
tính năng **alpha** và **mặc định tắt**: khi Fidune chưa bật cho bạn, mọi lệnh gọi đều trả về `not_enabled`.

1. Trong `experience.json` của entry, thêm dịch vụ `ai` và ghi rõ bạn dùng class nào, ai trả tiền:
   ```json
   "services": ["progress", "ai"],
   "ai": {"classes": ["text.fast"], "payer": "creator"}
   ```
   Các class là `text.fast`, `text.standard` và `text.deep`. Bạn chọn class, không bao giờ chọn model. `payer` là
   `creator`, `member_allowance` hoặc `person`. Chỉ `browser_game` hoặc `browser_tool` được dùng AI (quy tắc
   `SPC-36.ai`).
2. Trong bundle, gọi qua SDK client mà bạn vẫn chép vào:
   ```js
   try {
     const r = await Fidune.ai.text({class: "text.fast", system: "Give one short hint.",
                                     messages: [{role: "user", content: question}]});
     show(r.text);            // r.credits là số Fidune đã tính, đúng như Fidune báo
   } catch (e) {
     if (e.code === "unknown") retryLater(e.ref);   // thử lại với Fidune.ai.text({..., ref: e.ref}): chỉ tính một lần
     else show("No hint right now.");               // e.message nói lý do bằng lời dễ hiểu
   }
   ```
   Với một cuộc trò chuyện, hãy tạo một mã hex 32 ký tự và truyền nó vào `conversation` ở mỗi lệnh gọi của cuộc trò
   chuyện đó: Fidune sẽ làm tròn chi phí của chúng cùng nhau, không làm tròn lên từng lệnh gọi.
   Đừng bao giờ để khóa AI, tên model hay địa chỉ AI trong bundle. Fidune giữ chúng, và bước kiểm tra sẽ từ chối
   khóa và lệnh gọi mạng.
3. Lần đầu có người dùng AI trong trải nghiệm của bạn, Fidune hỏi họ trước. Fidune nói rõ những gì được gửi đi và
   gửi cho ai. Nếu họ từ chối, lệnh gọi kết thúc với `cancelled`. Trên thiết bị ở chế độ local, chỉ `text.fast` chạy
   được, bằng model trên chính thiết bị. Không có model đó thì câu trả lời là `not_available`. Không có gì được gửi
   lên cloud thay vào đó.
4. Bản xem thử local không bao giờ gọi AI. Sau cùng câu hỏi đó nó trả về `not_available`, vì vậy hãy kiểm tra rằng
   game của bạn vẫn chạy khi không có AI.

Tài liệu SDK: [space-sdk.md](spec/space-sdk.md#ai-through-fidune-ai_text-spc-36-alpha-off-by-default).

## Xử lý sự cố

### Mã thoát của dòng lệnh

| Mã | Nghĩa | Làm gì |
|---|---|---|
| `0` | OK | |
| `1` | Kiểm tra thất bại, trên máy bạn hoặc trên máy chủ Fidune | Đọc các dòng `[quy tắc] file`, sửa, chạy lại |
| `2` | Sai cách dùng hoặc lỗi trên máy: không có mạng, sai thư mục, file đăng nhập không an toàn | Xem lại lệnh và thư mục; kiểm tra kết nối mạng |
| `3` | Chưa đăng nhập trên máy này (ngoài terminal, hoặc với `--no-login`), hoặc lần đăng nhập bị từ chối, hoặc bốn mã liên tiếp đều hết giờ (mỗi mã 10 phút) | Chạy `login` và duyệt mã |
| `4` | Máy chủ Fidune từ chối | Đọc mã nó báo: `paused` (đợi tới giờ được ghi), `limit_reached` (thử lại ngày mai), `space_unavailable` (Space của bạn đang bị tạm giữ) |
| `5` | Lần duyệt đã hết hạn (sau 30 ngày) hoặc bị thu hồi trong Connected builders | Chạy `login`, duyệt mã mới, rồi push lại |

### Các lỗi bị từ chối thường gặp

Mỗi lần từ chối đều ghi mã quy tắc, và `push` thêm trang giải thích nó, ví dụ:

```
Step 2 of 4 failed: 1 problem(s); fix them and run push again. Nothing was uploaded.
  - [SPC-27.storage] tip.js: 'localStorage': browser storage (save progress through the SDK)
      how to fix: https://github.com/Fidune/agents/blob/skill-v3.9.0/spec/hosted.md (look for SPC-27.storage)
```

| Quy tắc | Vì sao | Cách sửa |
|---|---|---|
| `SPC-27.network` | các từ `fetch`, `XMLHttpRequest`, `WebSocket` và tương tự, kể cả trong chú thích | bỏ đi; bundle không có mạng |
| `SPC-27.storage` | `localStorage`, `sessionStorage`, `indexedDB`, cookie | lưu tiến độ bằng `Fidune.save` ([spec/space-sdk.md](spec/space-sdk.md)) |
| `SPC-27.eval` | `eval`, `new Function`, `document.write` | viết code bình thường |
| `SPC-08.remote` | script, style, ảnh hay font tải từ internet | đặt file vào thư mục và dùng đường dẫn tương đối |
| `SPC-09.inline` | code nằm trong `<script>…</script>` hoặc thuộc tính `onclick=` | chuyển code vào file `.js` |
| `SPC-08.secret` | thứ trông như khoá hoặc token | bỏ đi; không bao giờ đặt khoá trong file |
| `SPC-08.type`, `SPC-08.size` | loại file không được phép (SVG, WASM) hoặc quá nhiều, quá lớn | xem [rules/hosted.md](skills/fidune-studio/rules/hosted.md) |
| `SPC-11.profile` | công cụ hoặc ngôi nhà không phải `profile: "local"` | đặt `"profile": "local"` |
| `SPC-08.release` | `hosted.manifest` của entry không phải digest của bundle | chạy lại `bundle --hosted` và chép digest |
| `SAG-04.min_age` | đối tượng dưới 18 tuổi | `audience.min_age` phải từ 18 tới 21 |
| `SAG-06.pressure` | câu gây áy náy kiểu "don't lose your streak" | nói mà không gây áp lực |

Danh sách đầy đủ ở [rules/hosted.md](skills/fidune-studio/rules/hosted.md) và
[rules/age-and-safety.md](skills/fidune-studio/rules/age-and-safety.md).

### Trong app

- "Connected builders aren't available yet." hoặc "Drafts aren't available for your Space yet.": tính năng này đang
  tắt trong bản app hoặc môi trường của bạn. Hỏi đội Fidune.
- "That code isn't there any more": mã chỉ sống 10 phút. Làm lại trong trợ lý hoặc chạy lại `login`.
- "Preview this draft first": bấm Preview, rồi Publish.
- "This draft changed since you previewed it": xem thử lại.

## An toàn, tóm tắt

- Fidune dành cho người lớn: mọi thứ trong Space là 18+. Nhãn tuổi của trò chơi (4, 9, 12, 17) chỉ để ghi nhãn nội
  dung.
- Không gây áp lực hay áy náy để người ta quay lại; không giải thưởng, tiền, cá cược hay hộp quà ngẫu nhiên; không
  quảng cáo hay mua bán bên trong bundle.
- Không dữ liệu cá nhân (tên, email, số điện thoại, địa chỉ) trong bất cứ thứ gì bạn làm. Không bao giờ hỏi người chơi
  những thông tin đó.
- Chỉ dùng nội dung bạn sở hữu hoặc có giấy phép, và không dùng hình ảnh người thật khi chưa được họ cho phép.
- Không bao giờ đưa thông tin đăng nhập Fidune, khoá hay token cho trợ lý. Đăng nhập luôn là một mã bạn duyệt trên
  iPhone.
- Agent còn có lớp an toàn tối thiểu do Fidune thêm bằng code (nhãn AI, trả lời khủng hoảng, kiểm tra tuổi):
  [SAFETY.md](SAFETY.md).

## Đọc thêm

- [skills/fidune-studio/SKILL.md](skills/fidune-studio/SKILL.md): những gì trợ lý làm theo.
- [spec/push.md](spec/push.md): chi tiết `login`, `push`, `drafts`, `logout`.
- [spec/hosted.md](spec/hosted.md) và [spec/space-sdk.md](spec/space-sdk.md): định dạng bundle và những gì bundle
  được phép yêu cầu Fidune.
- [examples/hosted](examples/hosted) và [examples/space](examples/space): ví dụ hoàn chỉnh để sao chép.
