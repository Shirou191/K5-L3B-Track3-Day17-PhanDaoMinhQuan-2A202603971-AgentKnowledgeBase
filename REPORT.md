# Báo cáo Lab Day 17 — Agent Knowledge Base

**Họ tên:** Phan Đào Minh Quân · **MSSV:** 2A202603971 · **Provider / model:** `LLM_PROVIDER=claude-cli`, `MODEL_STRONG=claude-sonnet-5-5`, `MODEL_FAST=claude-haiku-5-5`

> Ghi chú: với `claude-cli`, số token là ước lượng (`approx_tokens`), không phải số đếm thật của API.

## 0. Đọc repo (mục 0.1)

1. **Công bằng:** mọi hệ thống gọi cùng `llm.chat()` và cùng `flat_rag.generate()` + `ANSWER_SYSTEM`, cùng model strong và `max_tokens`; chỉ *context* khác nhau. Cache hit vẫn cộng lại latency gốc nên chạy lại không "rẻ hơn". Token của thread con trong `llm.imap/pmap` được `_merge()` cộng vào `Usage` của thread gọi (thread-local), nên chi phí của một câu gồm cả các lời gọi song song.
2. **Metadata trang:** `url, title, section, prev, next, links, symbols` + body markdown, `slug` lấy từ tên file. `prev/next` → cạnh `NEXT` (Part 5) và `follow_links` (Part 3); `links` → `LINKS_TO` và `follow_links`; `symbols` → node `sym:`/`obj:`, cạnh `MENTIONS`/`MEMBER_OF` (Part 5), seed của GraphRAG (Part 6) và thống kê Part 1.
3. **Loại câu:** single_hop 13, multi_hop 4, cross_component 3, aggregation 2, unanswerable 2, conflict 1. Dự đoán trước khi chạy: flat thua ở `conflict` (q11: thấy một phía) và `multi_hop/cross_component` (cần 2 trang). Mục 7 cho thấy dự đoán chỉ đúng với `conflict`.

## 1. Khám phá corpus

Số liệu sinh bằng `python -m tools.corpus_stats`. Tổng: 110 trang, 66.975 từ.

| Section | Số trang | Số từ TB | Min | Max |
|---|---|---|---|---|
| timeline-js | 24 | 617 | 35 | 6257 |
| timeline-react | 21 | 595 | 40 | 5226 |
| examples | 13 | 92 | 18 | 373 |
| features | 12 | 861 | 258 | 2063 |
| installing | 10 | 602 | 119 | 1268 |
| basics | 8 | 991 | 194 | 2520 |
| best-practices | 7 | 613 | 188 | 1179 |
| integrations | 6 | 480 | 190 | 1373 |
| about | 5 | 425 | 264 | 637 |
| graph-nexus | 3 | 1430 | 221 | 2534 |
| site | 1 | 614 | 614 | 614 |

- **Dài nhất / ngắn nhất:** `graph-nexus-timeline-js-api` (6257 từ) / `examples-teammessages` (18 từ).
- **Cặp gần trùng** (Jaccard 5-gram ≥ 0,5): 17 cặp, 16 cặp là `timeline-js-*` ↔ `timeline-react-*` (cao nhất 0,98: `handling-time`, 0,97: `time-zones`); 1 cặp trong cùng section (`using-graph-nexus-with-react` ↔ `-with-vue`, 0,57).
- **Top symbol** (số trang): `Chart.load` 12, `Chart.layout` 10, `Chart.foreground` 8, `Graph.neighbours` / `Chart.merge` / `Chart.setProperties` / `Chart.expand` / `Chart.options` 6. 266 symbol, chỉ 34/110 trang khai báo symbol, 81 symbol xuất hiện ≥ 2 trang.
- **Link:** 347 link nội bộ; `graph-nexus-api` được 37 trang trỏ tới; 24 trang không có link ra.

**Nhận xét:** (i) gần 1/5 corpus là bản sao React/JS, nên top-k dễ bị lấp bởi hai chunk gần như giống nhau; (ii) một câu trả lời thường rải trên 2–3 trang (q11 cần 3 trang: pdf-export, security, third-party-libraries); (iii) corpus *cố ý* mâu thuẫn (PDF "không phụ thuộc" vs "dùng PDFKit"), nên chunk-level retrieval lấy đúng trang vẫn có thể chỉ đưa ra một phía; (iv) độ dài trang chênh 400 lần, nên cắt cố định làm vỡ ngữ cảnh ở trang dài.

## 2. Chunking, BM25, flat RAG

`python -m kb.chunking`: `fixed` 499 chunk (trung vị 1200 ký tự); `heading` 808 chunk (trung vị 386 ký tự, max 3577 — 2 section có một đoạn liền > 2000 ký tự không tách được theo dòng trống).

BM25 thuần (không embedding), top-6 chunk, quy về trang. Ô = số gold page có trong top-6 (số trang khác nhau trong 6 chunk). Prefix `graph-nexus-` được lược bớt.

| Câu hỏi | Loại | Gold page | `fixed` top-6 có gold? | `heading` top-6 có gold? |
|---|---|---|---|---|
| q01 | single_hop | integrations-webgl | 1/1 (4 trang) | 1/1 (3 trang) |
| q04 | single_hop | basics-combos, basics-layout-basics | 2/2 (3 trang) | 2/2 (3 trang) |
| q06 | multi_hop | features-self-links, features-graph-centrality | 2/2 (4 trang) | 2/2 (4 trang) |
| q09 | cross_component | basics-map-mode, basics-combos | 1/2 (3 trang) | 1/2 (3 trang) |
| q10 | cross_component | features-3d-view, basics-map-mode | 1/2 (5 trang) | 1/2 (4 trang) |
| q11 | conflict | features-pdf-export, about-security, integrations-third-party-libraries | 2/3 (5 trang) | **3/3** (6 trang) |
| q14 | cross_component | timeline-react-migration, timeline-js-migration | 2/2 (4 trang) | 2/2 (3 trang) |
| q18 | multi_hop | about-deprecation-process, installing-upgrading | 1/2 (5 trang) | 1/2 (4 trang) |
| q23 | multi_hop | about-performance, basics-combos, basics-layout-basics | 3/3 (3 trang) | 3/3 (3 trang) |
| **Tổng 23 câu có gold** | | 34 gold page | **30/34** | **31/34** |

Câu không liệt kê (q02, q03, q05, q07, q08, q12, q13, q15–q17, q19–q22) đều 1/1 hoặc 2/2 ở cả hai chiến lược. Gold bị trượt ở cả hai: q09 (`basics-combos`), q10 (`features-3d-view`), q18 (`about-deprecation-process`).

**Vì sao breadcrumb và tokenizer tách `camelCase` giúp BM25?**

- **Breadcrumb** (`title > section > heading` gắn vào đầu mỗi chunk): một chunk nằm sâu trong trang thường không nhắc lại tên tính năng (vd. "Set `type` to `'pdf'`…"). Có breadcrumb thì chunk vẫn chứa từ khoá của trang, nên BM25 khớp được với câu hỏi gọi tên tính năng. Breadcrumb còn giúp phân biệt 16 cặp `timeline-js-*` ↔ `timeline-react-*` gần trùng, vì chỉ có breadcrumb là khác. Điều này quan trọng nhất với `heading` chunking: chunk ngắn (trung vị 386 ký tự) dễ mất ngữ cảnh. Nhờ vậy `heading` lấy được cả 3 gold page của q11 (3/3), còn `fixed` chỉ được 2/3.
- **Tách camelCase**: `Chart.setProperties` → `chart`, `set`, `properties` (vẫn giữ token gốc `setproperties`). Người hỏi thường viết bằng ngôn ngữ tự nhiên ("set properties of a node"), còn tài liệu viết tên API. Nếu không tách thì hai bên không có token chung, BM25 cho điểm 0. Khi tách, câu hỏi tự nhiên khớp được symbol, và câu hỏi ghi đúng tên API vẫn khớp chính xác nhờ token gốc. Corpus có 266 symbol, 81 symbol xuất hiện ≥ 2 trang, nên đây là phần từ vựng rất quan trọng.

## 3. Agentic loop

Trace phát lại từ cache (`agentic_rag.answer`, `max_steps=4`). Phân bố số bước trên 25 câu: 1 bước ×19, 2 bước ×2 (q02, q07), 3 bước ×1 (q24), 4 bước ×3 (q17, q18, q25).

| Câu | Số bước | Chuỗi hành động | Dừng vì | Điểm |
|---|---|---|---|---|
| q01 (dừng ngay bước 1) | 1 | `answer` | judge: `sufficient=True` ngay từ kết quả search ban đầu | 1.0 |
| q17 (multi_hop) | 4 | `search("aggregate links known limitations release notes")` → `open_page(features-aggregate-links)` → `search("aggregate links beta breaking changes …")` → `answer` | judge: `sufficient=True` ở bước 4 | 1.0 |
| q18 (multi_hop) | 4 | `open_page(about-deprecation-process)` → `search(…)` → `search(…)` → `search("Graph Nexus next major version release date schedule")` | hết `max_steps` (`sufficient=False`) | 0.5 |
| q25 (phải `follow_links`, unanswerable) | 4 | `search("Svelte installation")` → `search(…)` → `follow_links(graph-nexus)` → `open_page(installing-installing-graph-nexus)` | hết `max_steps` (`sufficient=False`) | 1.0 |
| q24 (unanswerable) | 3 | `search(…)` → `search(…)` → `search("… enterprise license per seat price …")` (thêm 0 chunk mới) | kẹt: hành động không thêm bằng chứng mới | 1.0 |

Chi phí so với flat (trung bình / câu, từ `out/benchmark.md`):

| | flat | agentic | agentic / flat |
|---|---|---|---|
| LLM calls | 1.0 | 2.5 | ×2,5 |
| tokens in | 1117 | 2973 | ×2,7 |
| tokens out | 115 | 194 | ×1,7 |
| latency (s) | 7,63 | 17,48 | ×2,3 |
| cost / q (USD, placeholder) | 0,0034 | 0,0035 | ≈ ×1,0 (lời gọi judge dùng model fast, giá rẻ) |
| accuracy | 94% | 94% | — |

**Phân tích chi phí so với flat:**

- **Không mua thêm được độ chính xác:** agentic tốn gấp 2,5 lần số lời gọi, gấp 2,7 lần token vào và chậm hơn 2,3 lần, nhưng accuracy vẫn bằng flat (94%). Khác biệt theo loại câu là "hoà" giữa các nhóm: agentic thắng aggregation (100% so với 75%) nhưng thua nhẹ single_hop (96% so với 100%).
- **Chi phí bị dồn vào số ít câu khó:** 19/25 câu dừng ngay ở bước 1, nên chi phí phát sinh chủ yếu ở 6 câu nhiều bước (q02, q07, q17, q18, q24, q25). Trong đó 2 câu unanswerable (q24, q25) và q18 tiêu hết hoặc gần hết số bước mà không tìm thêm được bằng chứng. Đây là chi phí "đi tìm thứ không tồn tại".
- **USD gần bằng nhau là nhờ giá:** các lời gọi judge/planner chạy trên model fast, rẻ hơn khoảng 20 lần. Nếu cả loop chạy trên model strong thì chi phí sẽ tăng theo tỉ lệ token (~×2,5). Ngoài ra đây là giá placeholder.
- **Latency là cái giá thật:** 17,5 s/câu khó chấp nhận cho trợ lý tương tác. Agentic hợp lý hơn khi chỉ được bật cho câu mà judge đánh giá `sufficient=False` sau lượt search đầu. Ngoài ra nên dừng sớm khi một hành động không thêm chunk mới (như q24), thay vì đợi hết `max_steps`.

## 4. Compiled wiki

- 110 trang → 22 trang chủ đề; 16 trang near-duplicate bị gộp; `data/wiki/_lint.md` có 53 dòng lint (đa số bắt đầu bằng `CONFLICT:`), trải trên 15 chủ đề.
- Dòng `CONFLICT:` tìm được (trích nguyên văn, chủ đề `export`):
  > CONFLICT: PDF export needs no dependency because the PDF writer is built into Nexus [graph-nexus-features-pdf-export] vs PDF export uses PDFKit and can also use SVG-to-PDFKit [graph-nexus-integrations-third-party-libraries]

  > CONFLICT: PDF export needs no dependency because the PDF writer is built into Nexus [graph-nexus-features-pdf-export] vs PDF chart export requires importing PDFKit, and optionally SVG-to-PDFKit, as third-party plugins [graph-nexus-about-security]
- Kiểm tra trên trang gốc (`data/raw/`):
  - `graph-nexus-features-pdf-export.md:20` — *"None. The PDF writer is built into Nexus, so there is nothing extra to install, import or load with a script tag."*
  - `graph-nexus-about-security.md:27` — *"Using PDF chart export requires importing PDFKit and optionally SVG-to-PDFKit as third-party plugins."*
  - `graph-nexus-integrations-third-party-libraries.md:20,25` — *"Nexus has no required third-party runtime dependencies."* và *"PDF export uses PDFKit and can also use SVG-to-PDFKit."* (PDFKit còn được liệt kê ở mục license, dòng 45).

  **Kết luận về mâu thuẫn này:** đây là mâu thuẫn **thật**, không phải báo nhầm. Trang `features-pdf-export` nói rõ là "không cần cài, import hay nạp gì thêm". Ngược lại, `about-security` nói PDF export *requires importing* PDFKit. Trang `third-party-libraries` nằm giữa: câu "no required third-party runtime dependencies" có thể hiểu là PDFKit chỉ cần *khi dùng* PDF export. Tuy vậy, câu này vẫn trái với `features-pdf-export`, vì trang đó nói không cần gì kể cả khi dùng PDF export. Hai dòng `CONFLICT:` vì vậy chỉ ra cùng một mâu thuẫn từ hai nguồn, và cả hai đều đúng. Câu trả lời đúng cho người dùng phải nêu cả hai phía và chỉ rõ trang nào nói gì, thay vì chọn một phía.

  **Các dòng `CONFLICT:` khác:**
  Mình kiểm tra 4 dòng `CONFLICT:` khác trên `data/raw/`:

  | Dòng lint | Câu gốc | Đánh giá |
  |---|---|---|
  | **Render mode mặc định:** `auto` [about-performance] vs `WebGL` [basics-architecture, integrations-webgl] | `about-performance.md:34`: *"We recommend leaving Nexus in its default 'auto' mode…"*; `basics-architecture.md:34`: *"WebGL (default)"*; `integrations-webgl.md:35`: *"Nexus 3.5 and later use WebGL by default."* | **Mâu thuẫn nhẹ, có thể dung hoà.** Giá trị mặc định của tuỳ chọn là `auto`, và `auto` thường chọn WebGL khi trình duyệt hỗ trợ. Hai trang mô tả hai cấp khác nhau (giá trị option và renderer thực tế), nhưng không trang nào nói rõ quan hệ đó, nên lint báo là hợp lý. Chính dòng lint cũng ghi *"the sources do not say so"*. |
  | **Hardware acceleration:** WebGL cần bật [integrations-webgl] vs phải tắt để sửa font mờ trên Firefox/Windows [best-practices-troubleshooting] | (như trong dòng lint) | **Báo nhầm.** Đây là đánh đổi khi áp dụng một cách khắc phục sự cố cụ thể, không phải hai phát biểu trái nhau về cùng một sự thật. Thuộc dạng "hệ quả / điều kiện", không phải mâu thuẫn. |
  | **Layout mặc định trong combo:** `lens` [basics-layout-basics] vs `lens` cho combo tròn, `grid` cho combo chữ nhật [basics-combos] | `layout-basics.md:73`: *"Lens is the default layout for arranging items inside open combos."*; `combos.md:115, 236`: `'lens'` là mặc định cho combo tròn, `'grid'` cho combo chữ nhật | **Không trái nhau hoàn toàn, nhưng đáng báo.** `layout-basics` phát biểu quá chung (có lẽ viết trước khi có combo chữ nhật), còn `combos` cụ thể hơn và đúng hơn. Người dùng combo chữ nhật đọc `layout-basics` sẽ hiểu sai, nên đây là lỗi tài liệu thật thuộc dạng "chung vs cụ thể / lỗi thời". |
  | **Event folds mặc định** (`_lint.md:51`, chủ đề `timeline-component`): *"Event folds are shown by default [timeline-js-events] vs `showEventFolds` "stays false" among the defaults Graph Nexus applies to Timeline 2.0 [timeline-js-migration]"* | `timeline-js-events.md:121`: *"Event folds are shown by default."*; `timeline-js-migration.md:63, 70`: Graph Nexus ẩn event folds cho tới khi bật, `showEventFolds` = `false` | **Mâu thuẫn thật, lint đã bắt được.** Có thể dung hoà nếu hiểu "shown by default" là hành vi của Nexus Timeline gốc, còn bản nhúng trong Graph Nexus đổi mặc định. Trang `events` không nói điều này, nên người dùng sẽ hiểu sai. |

  **Tổng kết:** trong 4 dòng lint đã kiểm, 1 dòng báo nhầm (hardware acceleration) và 3 dòng là mâu thuẫn hoặc lỗi diễn đạt / lỗi thời có thật. Lint bắt quá tay ở dạng "đánh đổi / điều kiện", nhưng vẫn bắt được mâu thuẫn giữa hai trang khác nhau trong cùng chủ đề (events vs migration). Mâu thuẫn PDF vẫn là mâu thuẫn rõ nhất. Các dạng báo nhầm hay gặp: (i) hai câu về hai bản khác nhau (`timeline-js` vs `timeline-react`); (ii) "optional" vs "uses", tức là khác mức độ; (iii) hai câu đúng ở hai phiên bản khác nhau; (iv) đánh đổi hoặc điều kiện bị đọc thành mâu thuẫn.
- Chi phí index wiki (`out/index_costs.json`): 122 lời gọi, 216.933 token vào / 78.740 token ra (ước lượng, `claude-cli`), 1.686,7 s LLM (tổng các thread; wall time ~7 phút với 4 worker), `cost_usd` 0,6483 (theo giá `PRICE_*` placeholder trong `.env`).

## 5. Knowledge graph

`python -m kb.graph_build` (đầy đủ 110 trang): **1087 node, 4175 cạnh**. Chi phí lớp LLM: 100 lời gọi mới (10 trang đã cache từ lần thử `--limit 10`), 117.880 token vào / 49.799 token ra (ước lượng), 1.067,6 s LLM, `cost_usd` 0,7338 (giá placeholder).

| Loại node | Số lượng | Lớp |
|---|---|---|
| Page | 110 | deterministic |
| Section | 11 | deterministic |
| Symbol | 266 | deterministic |
| Object | 11 | deterministic |
| Feature | 166 | LLM |
| Option | 153 | LLM |
| Value | 120 | LLM |
| Method | 67 | LLM |
| Component | 66 | LLM |
| Library | 45 | LLM |
| Mode | 42 | LLM |
| Event | 30 | LLM |

| Quan hệ | Số cạnh | Lớp |
|---|---|---|
| MENTIONS | 434 | deterministic |
| LINKS_TO | 347 | deterministic |
| MEMBER_OF | 256 | deterministic |
| IN_SECTION | 110 | deterministic |
| NEXT | 95 | deterministic |
| CONFIGURED_BY | 250 | LLM |
| REQUIRES | 230 | LLM |
| PART_OF | 218 | LLM |
| DEFAULT_IS | 104 | LLM |
| ALTERNATIVE_TO | 57 | LLM |
| IGNORES | 45 | LLM |
| INCOMPATIBLE_WITH | 38 | LLM |
| REPLACED_BY | 20 | LLM |
| MENTIONED_IN | 1239 | derived |
| RELATED | 732 | derived |
| **Tổng** | 1242 det. / 962 LLM / 1971 derived | |

- Tỉ lệ triple bị loại (đếm lại từ output thô trong cache): LLM trả **963** triple, giữ **962**; sai ontology **0%** (0/963), sai evidence **0,1%** (1/963), head/tail rỗng 0, type ngoài ontology (bị ép về `Feature`) 0.

  **Vì sao bộ lọc gần như không loại gì?** Có hai nguyên nhân, và chúng che lấp nhau:
  - **Prompt đã ràng buộc ontology:** danh sách loại node và quan hệ được liệt kê sẵn, output là JSON có cấu trúc, và model strong tuân thủ rất tốt. Vì vậy 0% sai ontology là nhờ prompt, không phải nhờ bộ lọc. Bước kiểm tra ontology chỉ còn là lưới an toàn.
  - **`evidence_ok` (ngưỡng 0.7) chỉ kiểm tra *hình thức*:** nó đo xem câu evidence có xuất hiện (gần đúng) trong trang hay không. LLM thường chép nguyên câu từ trang, nên gần như luôn vượt ngưỡng. Bộ lọc **không** kiểm tra evidence có thật sự *hỗ trợ* triple hay không (đúng chiều head→tail, đúng loại quan hệ, đúng mức độ).
  - **Hệ quả:** tỉ lệ loại 0,1% không có nghĩa là 99,9% triple đúng, mà chỉ cho biết bộ lọc không đo độ đúng. Triple sai sẽ lọt lưới nếu chúng sai về *ngữ nghĩa* nhưng có evidence thật, ví dụ: đảo chiều quan hệ, nâng "can use" / "optionally" thành `REQUIRES`, hoặc gắn quan hệ của trang `timeline-js` cho thực thể chung. Muốn đo thật thì phải lấy mẫu ngẫu nhiên khoảng 50 triple rồi kiểm tra tay, hoặc dùng một lời gọi LLM thứ hai để kiểm tra kiểu NLI (evidence ⇒ triple?).
- 3 triple hữu ích nhất:
  1. `view3d -[INCOMPATIBLE_WITH]-> map mode` [features-3d-view]. Evidence: *"Map mode is always 2D: view3d is ignored while a map is shown."* Triple này trả lời trọn câu q10 (cross_component) chỉ trong một cạnh, và nối hai tính năng mà BM25 thường tách ra hai trang. Câu trả lời của graph cho q10 đúng với expected.
  2. `chart.combo().open -[INCOMPATIBLE_WITH]-> map mode` [basics-map-mode]. Evidence: *"You can't open combos in map mode. Open combos in network mode are closed during the transition to map mode."* Đây đúng là bằng chứng cho q09 (combo đóng lại khi chuyển sang map mode, không mở được trong map mode). Wiki trả lời q09 là "không có trong tài liệu" vì bản tóm tắt đã mất chi tiết này.
  3. `closed groups -[REPLACED_BY]-> lens` [timeline-js-migration, timeline-react-migration]. Evidence: *"instead of groups users can now open and close the lens."* Cạnh `REPLACED_BY` ghi thẳng quan hệ "cái gì thay cái gì", là thông tin quan trọng nhất khi migrate. Ở q13, agentic có đúng trang migration nhưng vẫn viết *"the documentation doesn't explicitly say what replaced closed groups"*. Triple này cho thấy tài liệu có nói rõ.

  Nhận xét chung: các quan hệ `REQUIRES`, `INCOMPATIBLE_WITH`, `REPLACED_BY` là thứ BM25 khó bắt được, vì chúng biến một câu điều kiện hoặc thay thế thành cạnh có hướng. Cụm `REPLACED_BY` trong `basics-events-basics` (`bind()` → `chart.on`, `mousedown` → `pointer-down`, `dragstart` → `drag-start`…) cũng rất hữu ích để trả lời câu hỏi migrate API.
- 1 triple sai lọt qua bộ lọc, và vì sao lọt:
  `Organic layout -[PART_OF]-> 3D view` [examples-view3d]. Evidence: *"Layout in 3D / Organic Hierarchy Sequential Radial Lens Structural"*

  Triple này **sai**: đoạn evidence là một hàng nút giao diện trong trang ví dụ, cho biết các layout này *chạy được* ở chế độ 3D. Layout organic không phải *thành phần* của 3D view. Cùng một dòng evidence sinh ra 6 triple sai giống hệt nhau (Organic, Hierarchy, Sequential, Radial, Lens, Structural `-[PART_OF]->` 3D view). Một hàng nút khác trên cùng trang (*"Camera and look / Auto rotate Fog Shading Reset camera"*) sinh thêm 4 triple cùng kiểu (Auto rotate, Fog, Shading, Reset camera `-[PART_OF]->` 3D view): tổng cộng **10** cạnh `PART_OF` từ nhãn giao diện của một trang ví dụ, làm phình graph bằng cạnh rác.

  **Vì sao lọt:** evidence là chuỗi có thật trong trang nên `evidence_ok` vượt ngưỡng 0.7. Hai node `Mode`/`Feature` và quan hệ `PART_OF` đều thuộc ontology. Không bước nào kiểm tra câu evidence có *suy ra được* triple hay không. Đây cũng là lỗi mà heuristic "head/tail không xuất hiện trong evidence" bắt được: "Organic layout" và "3D view" không có nguyên văn trong evidence. Heuristic này có thể đưa vào bộ lọc với giá rẻ.

  **Một triple "đúng nhưng nguy hiểm":** `PDF export -[REQUIRES]-> PDFKit` [about-security] khớp evidence, nhưng chỉ ghi một phía của mâu thuẫn q11, và graph không có cơ chế đánh dấu mâu thuẫn. Vì vậy GraphRAG trả lời q11 một cách tự tin ("PDFKit is required") và bị judge cho 0.5.

## 6. GraphRAG

- q11: trang nào lọt vào subgraph? So với top-6 của flat (`*` = gold page; bỏ prefix `graph-nexus-`):

| Hệ thống | Trang trong context | Recall | Điểm | Context tokens |
|---|---|---|---|---|
| flat | `*integrations-third-party-libraries`, `*about-security`, `basics-architecture`, `graph-nexus`, `features-chart-export`, `*features-pdf-export` | 3/3 | 0.5 | 876 |
| agentic | `*integrations-third-party-libraries`, `*about-security`, `basics-architecture`, `graph-nexus` | 2/3 | 0.5 | 595 |
| graph | `graph-nexus`, `*features-pdf-export`, `installing-using-graph-nexus-with-plain-javascript`, `installing-graph-nexus-and-typescript`, `best-practices-asynchronous-javascript`, `installing-upgrading` | 1/3 | 0.5 | 2658 |
| hybrid | graph (6 trang trên) + `*integrations-third-party-libraries`, `*about-security`, `basics-architecture` | 3/3 | 0.5 | 3214 |
| wiki | 14 trang nguồn (gồm cả 3 gold) | 3/3 | **1.0** | 1778 |

  Lý do judge cho graph 0.5: *"The answer confidently states that PDFKit (optionally SVG-to-PDFKit) is required but never flags that the PDF Export page contradicts this…"*

  **Phân tích q11: vì sao flat/hybrid có đủ 3 gold mà vẫn 0.5, còn wiki được 1.0?**
  - **Có trang chưa chắc đã có câu:** flat lấy theo *chunk*, rồi quy về trang. Recall 3/3 nghĩa là mỗi trang gold có ít nhất một chunk trong top-6, chứ không đảm bảo chunk đó chứa đúng câu then chốt. Chunk của `features-pdf-export` lọt vào có thể là phần cách gọi API, không phải câu "None. The PDF writer is built into Nexus…".
  - **Số đông thắng:** kể cả khi cả hai phía đều có trong context, hai trang (`about-security`, `third-party-libraries`) cùng nói "PDFKit", chỉ một trang nói "không cần gì". Generator ưu tiên phía có nhiều bằng chứng và trả lời dứt khoát, vì `ANSWER_SYSTEM` không yêu cầu kiểm tra mâu thuẫn. Hybrid còn tệ hơn ở điểm này: 3214 token, trong đó phần lớn là trang `installing-*` không liên quan, làm câu then chốt bị chìm.
  - **Wiki làm việc phát hiện mâu thuẫn từ lúc index:** wiki đã so sánh các nguồn *lúc compile* và ghi kết quả thành dòng `CONFLICT: A [nguồn] vs B [nguồn]` ngay trong context. Generator không cần tự phát hiện mâu thuẫn, chỉ cần đọc lại. Đây là khác biệt về *dạng* thông tin, không phải về số trang (recall của cả ba đều 3/3).
  - **Bài học:** với câu loại conflict, recall không phải nút thắt. Nút thắt là bước tổng hợp. Cách sửa rẻ cho flat là thêm vào prompt chỉ dẫn "nếu các nguồn trái nhau, nêu cả hai và trích nguồn", hoặc đưa `_lint.md` vào làm một nguồn retrieval.
- Bỏ hub cut-off thì sao (số node, chất lượng câu trả lời):
  Thí nghiệm: `python -m tools.hub_experiment` (đầy đủ trong `out/hub_experiment.md`).

  | Cấu hình | Số node trong subgraph | Số cạnh | Số trang trong context | Context tokens | Recall | Điểm |
  |---|---|---|---|---|---|---|
  | có hub cut-off (`HUB_DEGREE=40`) | 275 | 574 | 6 | 2658 | 1/3 | 0.5 |
  | bỏ hub cut-off | 440 | 1155 | 6 (cùng 6 trang) | 2658 | 1/3 | 0.5 |

  Trên toàn bộ 25 câu (trung bình): `HUB_DEGREE` 20 / 40 / 80 / không cut-off → nodes 187 / 302 / 463 / 586, context tokens 2597 / 2579 / 2630 / 2623, page recall 79% / 68% / 64% / 64%. Trên 8 câu `multi_hop + cross_component + conflict`: tổng điểm 5,0/8 ở cả cut=40 và không cut-off, điểm từng câu giống hệt.

  **Nhận xét:**
  - **Subgraph phình to nhưng context không đổi:** bỏ cut-off thì subgraph của q11 tăng từ 275 lên 440 node và số cạnh tăng gấp đôi (574 → 1155), vì việc mở rộng đi qua các hub như `graph-nexus` và `graph-nexus-api` (37 trang trỏ tới). Context vẫn đúng 6 trang và 2658 token, vì GraphRAG chỉ lấy top trang theo ngân sách cố định. Dự đoán ban đầu "context dài hơn" là **sai**: phần phình ra bị cắt bỏ trước khi tới generator.
  - **Hub làm hỏng việc *xếp hạng*, không làm phình context:** trên 25 câu, cut-off chặt hơn thì recall cao hơn (`HUB_DEGREE=20`: 79%; 40: 68%; 80 và không cut-off: 64%). Các trang hub có nhiều cạnh nên được cộng điểm và chen vào top-6, đẩy trang gold ra ngoài. Ở q11, các trang chung chung như `graph-nexus`, `installing-*` và `best-practices-asynchronous-javascript` chiếm chỗ của hai trang gold.
  - **Điểm không đổi trên nhóm khó:** 5,0/8 ở cả `cut=40` và không cut-off, điểm từng câu giống hệt nhau. Phần recall mất đi (68% → 64%) rơi vào các câu vốn đã sai hoặc không ảnh hưởng tới câu trả lời.
  - **Kết luận:** hub cut-off có tác dụng ở *recall*, và `HUB_DEGREE=20` (recall 79%) tốt hơn mặc định 40. Nên chạy lại benchmark với 20 để xem accuracy của graph có tăng không (chưa chạy). Dù vậy, recall 79% vẫn thấp hơn flat (93%).

## 7. Benchmark

25 câu · 6 hệ thống · 150/150 dòng, 0 lỗi · generator = judge = `claude-sonnet-5-5` · giá `PRICE_*` placeholder (strong 2/10, fast 0,1/0,5 USD per 1M token) · token ước lượng (`claude-cli`).

| system | accuracy | gold-page recall | latency (s) | LLM calls | tokens in / out | cost / q (USD) | errors |
|---|---|---|---|---|---|---|---|
| closed_book | 14% | 0% | 11.00 | 1.0 | 47 / 172 | 0.0018 | 0 |
| flat | 94% | 93% | 7.63 | 1.0 | 1117 / 115 | 0.0034 | 0 |
| agentic | 94% | 94% | 17.48 | 2.5 | 2973 / 194 | 0.0035 | 0 |
| wiki | 78% | 93% | 5.94 | 1.0 | 1637 / 98 | 0.0043 | 0 |
| graph | 80% | 68% | 6.27 | 1.0 | 2743 / 85 | 0.0063 | 0 |
| hybrid | 92% | 98% | 4.88 | 1.0 | 3001 / 109 | 0.0071 | 0 |

| type | closed_book | flat | agentic | wiki | graph | hybrid |
|---|---|---|---|---|---|---|
| aggregation (n=2) | 0% | 75% | 100% | 100% | 75% | 75% |
| conflict (n=1) | 0% | 50% | 50% | 100% | 50% | 50% |
| cross_component (n=3) | 0% | 100% | 100% | 67% | 67% | 100% |
| multi_hop (n=4) | 12% | 88% | 88% | 75% | 62% | 88% |
| single_hop (n=13) | 12% | 100% | 96% | 73% | 88% | 96% |
| unanswerable (n=2) | 75% | 100% | 100% | 100% | 100% | 100% |

Chi phí index một lần: wiki 122 lời gọi, 216.933 / 78.740 token, 0,6483 USD; graph 100 lời gọi, 117.880 / 49.799 token, 0,7338 USD (giá placeholder). Bảng điểm từng câu: xem `out/benchmark.md`.

Nhóm `multi_hop + cross_component + conflict` (8 câu, tổng điểm): flat 7,0/8 (87,5%), hybrid 7,0/8 (87,5%), graph 5,0/8 (62,5%) — không đạt điều kiện bonus "graph thắng ≥ 15 điểm %".

1. **Hệ thống thắng ở từng loại câu, và vì sao:**
   - **single_hop:** flat thắng (100%). Một trang là đủ, BM25 + heading chunk lấy trúng, nên thêm bước hay thêm context chỉ thêm nhiễu.
   - **multi_hop / cross_component:** flat, agentic và hybrid hoà nhau (88% / 100%). BM25 top-6 thường đã lấy được cả 2 trang (30–31/34 gold), nên lợi thế "đi theo cạnh" của graph không phát huy. Graph thua (62% / 67%) vì seed theo symbol bỏ sót trang (chỉ 34/110 trang khai báo symbol).
   - **aggregation:** agentic và wiki thắng (100%). Agentic gom bằng nhiều lượt search; wiki đã tổng hợp sẵn theo chủ đề từ lúc index.
   - **conflict:** chỉ wiki đúng (100%), nhờ dòng `CONFLICT:` đưa cả hai phía vào context một cách tường minh (xem mục 6).
   - **unanswerable:** mọi hệ thống có retrieval đều đạt 100%.
   - **Tổng thể:** flat và agentic đồng hạng 94%, nhưng flat nhanh gấp 2,3 lần và chỉ cần 1 lời gọi LLM.
2. **Recall có giải thích được accuracy không? Trường hợp recall cao mà vẫn sai:** chỉ giải thích được một phần. Recall thấp kéo accuracy xuống (closed_book 0% / 14%, graph 68% / 80%), nhưng recall cao không đủ để trả lời đúng:
   - **q11:** flat và hybrid có recall 3/3 mà vẫn chỉ được 0.5. Lỗi nằm ở bước tổng hợp, không phải retrieval.
   - **hybrid:** recall cao nhất (98%) nhưng accuracy (92%) thấp hơn flat (94%). Context gấp 2,7 lần (3001 so với 1117 token) làm loãng thông tin.
   - **wiki:** recall 93% nhưng accuracy chỉ 78%. Recall của wiki được tính theo trang nguồn của trang chủ đề nên bị thổi phồng. Context thực tế là bản tóm tắt, chi tiết (giá trị option, tên method) đã mất trong lúc compile, nên single_hop của wiki chỉ đạt 73%.
3. **Điểm hoà vốn của wiki / graph (cách tính và kết quả):** công thức N\* = C_index / (c_flat − c_X), chỉ có nghĩa khi c_X < c_flat.
   - **Theo USD: không bao giờ hoà vốn.** Chi phí mỗi câu của wiki (0,0043) và graph (0,0063) đều cao hơn flat (0,0034), nên chi phí index (0,65 / 0,73 USD) không bao giờ thu hồi được, mà accuracy còn thấp hơn.
   - **Theo latency:** wiki nhanh hơn flat 1,69 s/câu → N\* ≈ 1686,7 / 1,69 ≈ **1000 câu** (hoặc ≈ 250 câu nếu tính theo wall time ~420 s); graph nhanh hơn 1,36 s → N\* ≈ 1067,6 / 1,36 ≈ **785 câu**; hybrid (dùng index graph) nhanh hơn 2,75 s → N\* ≈ **390 câu**.
   - **Lưu ý:** latency qua `claude-cli` dao động nhiều, nên các ước lượng trên rất thô. Lợi ích thật của wiki là bắt được mâu thuẫn, không phải chi phí.
4. **Kiểm tra tay 7 câu (review pack): đồng ý với judge 7/7.** Tự chấm từng câu trước khi xem điểm judge; điểm judge lấy từ bảng *Per-question scores* trong `out/benchmark.md`.

   | Câu | Hệ thống | Loại | Điểm của tôi | Điểm judge | Đồng ý? | Ghi chú |
   |---|---|---|---|---|---|---|
   | q11 | flat | conflict | 0.5 | 0.5 | ✓ | Chỉ nêu phía PDFKit. Câu cuối tự "dung hoà" ("chỉ cần cho tính năng tuỳ chọn") thay vì nêu mâu thuẫn, và không trích trang `features-pdf-export`. |
   | q18 | flat | multi_hop | 0.5 | 0.5 | ✓ | Có 2/3 ý (chỉ ở major release sau, báo trước ≥ 6 tháng), thiếu ý "major release khoảng 1 lần/năm". Suy ra "không sớm hơn 1/6/2027" là hợp lý, nhưng bỏ qua việc major release tiếp theo có thể muộn hơn nhiều. |
   | q09 | wiki | cross_component | 0 | 0 | ✓ | Trả lời "không có trong tài liệu", trong khi `basics-map-mode` nói rõ. Wiki mất chi tiết khi compile. |
   | q10 | graph | cross_component | 1 | 1 | ✓ | Đủ cả 2 ý, có trích nguồn, thêm chi tiết đúng (bands, time bar vẫn 2D). |
   | q01 | wiki | single_hop | 0 | 0 | ✓ | Câu dễ nhất (gọi `GraphNexus.webGLSupport()`) mà wiki vẫn "không có trong tài liệu": tên method bị mất trong bản tóm tắt. |
   | q13 | agentic | single_hop | 0.5 | 0.5 | ✓ | Liệt kê đủ các API bị xoá, nhưng lại nói tài liệu *"doesn't explicitly say what replaced closed groups"*. Thực ra trang migration có viết *"instead of groups users can now open and close the lens"* (xem triple `REPLACED_BY` ở mục 5). Câu trả lời đúng nội dung nhưng sai ở phần khẳng định. |
   | q17 | graph | multi_hop | 0 | 0 | ✓ | "Không có trong tài liệu". Subgraph không lấy được `features-aggregate-links` và `about-alpha-beta-features`. Agentic trả lời đúng câu này sau 4 bước. |

   **Quan sát thêm:** cả 3 câu 0 điểm (q09 wiki, q01 wiki, q17 graph) đều có dạng *"The documentation does not cover this."* Wiki và graph khi thiếu bằng chứng sẽ **từ chối trả lời** thay vì bịa. Vì vậy cả hai đạt 100% ở unanswerable nhưng mất điểm ở single_hop. Đây là lỗi recall hoặc mất chi tiết, không phải hallucination.

   **Thiên lệch có thể có khi judge cùng model với generator:**
   - **Self-preference:** model có xu hướng chấm cao văn phong và cách lập luận giống của chính nó.
   - **Dễ dãi với câu trả lời tự tin, trôi chảy:** câu trả lời mạch lạc dễ được chấm cao dù thiếu ý.
   - **Chung điểm mù:** nếu generator không nhận ra mâu thuẫn thì judge cũng có thể bỏ qua. Tuy vậy, ở q11 judge vẫn phát hiện được, nên thiên lệch này không tuyệt đối.
   - **Cách giảm:** dùng judge khác họ model, hoặc chấm theo rubric liệt kê các ý bắt buộc.

**Giới hạn của kết quả:**

- **Cỡ mẫu nhỏ:** 25 câu; conflict chỉ có 1 câu, aggregation 2 câu. Mỗi câu ở các nhóm này chiếm 50–100 điểm %, nên chênh lệch theo loại câu không có ý nghĩa thống kê.
- **Chạy 1 lần duy nhất (có cache):** không đo được phương sai do sampling.
- **Giá placeholder và token ước lượng:** giá `PRICE_*` không phải giá thật, token là `approx_tokens` của `claude-cli`, nên USD chỉ dùng để so sánh tương đối.
- **Judge = generator:** dễ bị thiên lệch như trên.
- **Latency gồm overhead của CLI:** số tuyệt đối không phản ánh API thật.
- **Chỉ một corpus:** 110 trang, cố ý cài mâu thuẫn; kết quả có thể không tổng quát hoá.

## 8. Khuyến nghị

> *"Với một bộ tài liệu SDK thật của công ty, tôi sẽ chọn **flat RAG (BM25 + heading chunking + breadcrumb + tokenizer tách camelCase) làm mặc định, chuyển sang agentic loop khi judge báo thiếu bằng chứng, và chạy lint mâu thuẫn kiểu wiki như một bước offline** vì..."*

Flat đạt accuracy cao nhất (94%) với chi phí và độ phức tạp thấp nhất, không cần index bằng LLM, và khi tài liệu thay đổi chỉ cần index lại BM25. Agentic chỉ đáng dùng cho phần nhỏ câu khó (19/25 câu dừng ngay ở bước 1), nên dùng như fallback thì gần như không tốn thêm, nhưng cách này tránh được latency ×2,3 cho mọi câu. Lợi thế duy nhất không thay thế được của wiki là phát hiện mâu thuẫn (q11: wiki 1.0, các hệ thống khác 0.5). Kết quả này nên được dùng để **sửa chính tài liệu** và bổ sung chỉ dẫn "nêu cả hai phía" vào prompt, thay vì trả tiền compile và chịu mất chi tiết (single_hop chỉ 73%) ở mỗi lần truy vấn. Knowledge graph tốn chi phí index lớn nhất nhưng recall thấp nhất (68%), nên chỉ nên cân nhắc khi bộ câu hỏi chủ yếu xoay quanh quan hệ giữa các API (`REQUIRES`, `INCOMPATIBLE_WITH`).