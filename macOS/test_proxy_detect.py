# -*- coding: utf-8 -*-
"""验证 _detect_proxies 对真实素材命名的识别效果（含已知缺陷回归用例）"""
import queue
import threading
import main

def mk(name, w, h, size_mb, folder="Day1", audio_only=False, is_img=False, dur=10.0, fps=0.0, ch=0,
       tch=None, tracks=1):
    m = main.VideoMetadata()
    m.filename = name
    m.full_path = f"/test/{folder}/{name}"
    m.rel_path = f"{folder}/{name}" if folder else name
    m.root_folder = "/test"
    m.width = w
    m.height = h
    m.resolution = f"{w}x{h}"
    m.file_size = size_mb * 1024 * 1024
    m.is_audio_only = audio_only
    m.is_image = is_img
    m.duration = dur
    m.frame_rate_val = fps
    m.frame_rate_str = f"{fps:g} fps" if fps else ""
    m.channels = ch
    # V58：合计声道数（多条音轨求和）。默认与首轨相同，模拟单轨文件
    m.total_channels = ch if tch is None else tch
    m.audio_tracks = tracks
    m.channel_config = {1: "单声道", 2: "立体声"}.get(ch, f"{ch}声道" if ch else "")
    return m

def run(cases, label):
    q = queue.Queue()
    rp = main.ReportProcessor(q, threading.Event())
    metas = [c[0] for c in cases]
    filtered, stats = rp._detect_proxies(metas)
    print(f"\n===== {label} =====")
    for m in metas:
        tag = []
        if m.is_proxy:
            tag.append("IS_PROXY")
        if m.has_proxy:
            tag.append(f"has_proxy->{m.proxy_meta.filename if m.proxy_meta else None}")
        print(f"  {m.full_path:<48} {' '.join(tag) if tag else '(未标记)'}")
    shown = [m.filename for m in filtered]
    print(f"  -> 报告中展示: {shown}")
    return metas, filtered

def expect(metas, label, proxy_set, source_set):
    """校验：proxy_set 里的文件名必须被标记为代理；source_set 必须保留展示"""
    ok = True
    for m in metas:
        if m.filename in proxy_set and not m.is_proxy:
            print(f"  ✗ 期望隐藏但未隐藏: {m.filename}")
            ok = False
        if m.filename in source_set and m.is_proxy:
            print(f"  ✗ 期望展示但被隐藏: {m.filename}")
            ok = False
    print(f"  {'✓ 通过' if ok else '✗ 失败'}: {label}")
    return ok

all_ok = True

# ---- 场景1: 同名不同扩展名（需求1）----
m, f = run([
    (mk("A001_C001.mp4", 3840, 2160, 2048),),
    (mk("A001_C001.mov", 1920, 1080, 320),),
], "场景1 同名不同后缀 mp4+mov")
all_ok &= expect(m, "场景1", {"A001_C001.mov"}, {"A001_C001.mp4"})

# ---- 场景2: 代理多一个 S03 后缀（需求2，原代码体积差<1.5倍时漏判）----
m, f = run([
    (mk("A001_C001.mp4", 3840, 2160, 2048),),
    (mk("A001_C001_S03.mp4", 1920, 1080, 300),),
], "场景2 代理带 _S03 后缀")
all_ok &= expect(m, "场景2", {"A001_C001_S03.mp4"}, {"A001_C001.mp4"})

# ---- 场景2b: _S03 同分辨率、体积只差1.3倍（原代码漏判的关键用例）----
m, f = run([
    (mk("CLIP001.mp4", 1920, 1080, 900),),
    (mk("CLIP001_S03.mov", 1920, 1080, 690),),
], "场景2b 同分辨率_S03，体积只差1.3倍")
all_ok &= expect(m, "场景2b", {"CLIP001_S03.mov"}, {"CLIP001.mp4"})

# ---- 场景3: 标准 _Proxy 关键词 ----
m, f = run([
    (mk("CLIP001.mp4", 3840, 2160, 2048),),
    (mk("CLIP001_Proxy.mov", 1920, 1080, 300),),
], "场景3 标准 _Proxy 关键词")
all_ok &= expect(m, "场景3", {"CLIP001_Proxy.mov"}, {"CLIP001.mp4"})

# ---- 场景4: 跨文件夹同名（原代码误判：Day2 的 A001 被当成代理隐藏）----
m, f = run([
    (mk("A001.mp4", 3840, 2160, 2048, folder="Day1"),),
    (mk("A001.mp4", 3840, 2160, 1900, folder="Day2"),),
    (mk("B001.mp4", 3840, 2160, 2048, folder="Day1"),),
], "场景4 跨文件夹同名")
all_ok &= expect(m, "场景4", set(), {"A001.mp4", "B001.mp4"})

# ---- 场景5: 同组多代理（原代码 _Proxy_Low 漏判，仍展示）----
m, f = run([
    (mk("CLIP001.mp4", 3840, 2160, 2048),),
    (mk("CLIP001_Proxy.mov", 1920, 1080, 320),),
    (mk("CLIP001_Proxy_Low.mp4", 960, 540, 45),),
], "场景5 同组多代理")
all_ok &= expect(m, "场景5", {"CLIP001_Proxy.mov", "CLIP001_Proxy_Low.mp4"}, {"CLIP001.mp4"})

# ---- 场景6: 只有代理文件没有源（源是R3D等不支持格式，保持展示）----
m, f = run([
    (mk("A001_C001_Proxy.mov", 1920, 1080, 300),),
    (mk("A001_C002_Proxy.mov", 1920, 1080, 300),),
], "场景6 只有代理（无源，保持展示）")
all_ok &= expect(m, "场景6", set(), {"A001_C001_Proxy.mov", "A001_C002_Proxy.mov"})

# ---- 场景7: 跨文件夹 _Proxy 关键词（Proxy 子文件夹 + 源在根目录）----
m, f = run([
    (mk("A001_C001.mov", 3840, 2160, 2048, folder=""),),
    (mk("A001_C001_Proxy.mov", 1920, 1080, 300, folder="Proxy"),),
    (mk("A002_C001.mov", 3840, 2160, 1900, folder=""),),
    (mk("A002_C001_Proxy.mov", 1920, 1080, 290, folder="Proxy"),),
], "场景7 跨文件夹 _Proxy 关键词")
all_ok &= expect(m, "场景7", {"A001_C001_Proxy.mov", "A002_C001_Proxy.mov"},
                  {"A001_C001.mov", "A002_C001.mov"})

# ---- 场景8: 大小写不一致 ----
m, f = run([
    (mk("A001_C001.mp4", 3840, 2160, 2048),),
    (mk("a001_c001_S03.mov", 1920, 1080, 300),),
], "场景8 大小写不一致")
all_ok &= expect(m, "场景8", {"a001_c001_S03.mov"}, {"A001_C001.mp4"})

# ---- 场景9: 代理的代理链（_Proxy + _Proxy_Low，源在根目录，代理在Proxy子目录）----
m, f = run([
    (mk("CLIP001.mp4", 3840, 2160, 2048, folder=""),),
    (mk("CLIP001_Proxy.mov", 1920, 1080, 320, folder="Proxy"),),
    (mk("CLIP001_Proxy_Low.mp4", 960, 540, 45, folder="Proxy"),),
], "场景9 跨文件夹代理链")
all_ok &= expect(m, "场景9", {"CLIP001_Proxy.mov", "CLIP001_Proxy_Low.mp4"}, {"CLIP001.mp4"})

# ---- 场景10: 纯音频同名 ----
m, f = run([
    (mk("INT001.mp4", 1920, 1080, 800),),
    (mk("INT001.wav", 0, 0, 80, audio_only=True),),
], "场景10 视频+同名音频")
all_ok &= expect(m, "场景10", {"INT001.wav"}, {"INT001.mp4"})

# ---- 场景11: 相似词不误判（clip vs clips / apple vs apply）----
m, f = run([
    (mk("clip.mp4", 1920, 1080, 800),),
    (mk("clips.mp4", 1920, 1080, 810),),
    (mk("apple.mp4", 1920, 1080, 800),),
    (mk("apply.mp4", 1920, 1080, 810),),
], "场景11 相似词不误判")
all_ok &= expect(m, "场景11", set(), {"clip.mp4", "clips.mp4", "apple.mp4", "apply.mp4"})

# ---- 场景12: 长摄像机名 + S03 ----
m, f = run([
    (mk("A001_C001_240101.mov", 4096, 2160, 2500),),
    (mk("A001_C001_240101_S03.mov", 2048, 1080, 400),),
], "场景12 长摄像机名+S03")
all_ok &= expect(m, "场景12", {"A001_C001_240101_S03.mov"}, {"A001_C001_240101.mov"})

# ---- 场景13: 无分隔符后缀（CLIP001 vs CLIP001S03）----
m, f = run([
    (mk("CLIP001.mp4", 3840, 2160, 2048),),
    (mk("CLIP001S03.mp4", 1920, 1080, 300),),
], "场景13 无分隔符S03后缀")
all_ok &= expect(m, "场景13", {"CLIP001S03.mp4"}, {"CLIP001.mp4"})

# ---- 场景14: 同文件夹同名同规格（无法区分，不应报错）----
m, f = run([
    (mk("DUP001.mp4", 1920, 1080, 500),),
    (mk("DUP001.mov", 1920, 1080, 500),),
], "场景14 同名同规格")
all_ok &= expect(m, "场景14", {"DUP001.mov"}, {"DUP001.mp4"})

# ---- 场景15: 三个真实素材混合（多卡多天，验证不误伤）----
m, f = run([
    (mk("A001_C001.mov", 3840, 2160, 2048, folder="Card1"),),
    (mk("A001_C001_Proxy.mov", 1920, 1080, 300, folder="Card1"),),
    (mk("A001_C002.mov", 3840, 2160, 2100, folder="Card1"),),
    (mk("A001_C002_Proxy.mov", 1920, 1080, 310, folder="Card1"),),
    (mk("A001_C001.mov", 3840, 2160, 2048, folder="Card2"),),
    (mk("A001_C001_Proxy.mov", 1920, 1080, 300, folder="Card2"),),
], "场景15 多卡混合")
all_ok &= expect(m, "场景15",
                  {"A001_C001_Proxy.mov", "A001_C002_Proxy.mov"},
                  {"A001_C001.mov", "A001_C002.mov"})

# ---- 场景16: A机/A机-代理 真实布局：S03无分隔符跨文件夹（实测失败用例）----
m, f = run([
    (mk("A001C001_260815SL.MP4", 3840, 2160, 768, folder="A机"),),
    (mk("A001C002_260815YG.MP4", 3840, 2160, 700, folder="A机"),),
    (mk("A001C003_260815UV.MP4", 3840, 2160, 720, folder="A机"),),
    (mk("A001C001_260815SLS03.MP4", 1920, 1080, 64, folder="A机-代理"),),
    (mk("A001C002_260815YGS03.MP4", 1920, 1080, 60, folder="A机-代理"),),
    (mk("A001C003_260815UVS03.MP4", 1920, 1080, 62, folder="A机-代理"),),
], "场景16 A机-代理 S03无分隔符跨文件夹")
all_ok &= expect(m, "场景16",
                  {"A001C001_260815SLS03.MP4", "A001C002_260815YGS03.MP4", "A001C003_260815UVS03.MP4"},
                  {"A001C001_260815SL.MP4", "A001C002_260815YG.MP4", "A001C003_260815UV.MP4"})

# ---- 场景17: A机/A机-代理 真实布局：同名不同扩展名跨文件夹（C机模式）----
m, f = run([
    (mk("DJI_20260815143941_0312_D.MP4", 3840, 2160, 800, folder="C机"),),
    (mk("DJI_20260815144004_0313_D.MP4", 3840, 2160, 810, folder="C机"),),
    (mk("DJI_20260815143941_0312_D.mp4", 1920, 1080, 70, folder="C机-代理"),),
    (mk("DJI_20260815144004_0313_D.mp4", 1920, 1080, 71, folder="C机-代理"),),
], "场景17 C机-代理 同名跨文件夹")
all_ok &= expect(m, "场景17",
                  {"DJI_20260815143941_0312_D.mp4", "DJI_20260815144004_0313_D.mp4"},
                  {"DJI_20260815143941_0312_D.MP4", "DJI_20260815144004_0313_D.MP4"})

# ---- 场景18: 同文件夹内 S03 无分隔符（旧版纯字母延长防护误杀）----
m, f = run([
    (mk("A001C001_260815SL.MP4", 3840, 2160, 768),),
    (mk("A001C001_260815SLS03.MP4", 1920, 1080, 64),),
    (mk("clip.mp4", 1920, 1080, 100),),
    (mk("clips.mp4", 1920, 1080, 101),),
], "场景18 同文件夹 S03 无分隔符 + clips不误判")
all_ok &= expect(m, "场景18",
                  {"A001C001_260815SLS03.MP4"},
                  {"A001C001_260815SL.MP4", "clip.mp4", "clips.mp4"})

# ---- 场景19: 多卡同名源 + 代理文件夹（唯一性保护，不误配）----
m, f = run([
    (mk("A001C001_260815SL.MP4", 3840, 2160, 768, folder="A机"),),
    (mk("A001C001_260815SL.MP4", 3840, 2160, 768, folder="B机"),),
    (mk("A001C001_260815SLS03.MP4", 1920, 1080, 64, folder="A机-代理"),),
], "场景19 多卡同名+代理文件夹（A机-代理可推导，仍配对A机）")
all_ok &= expect(m, "场景19",
                  {"A001C001_260815SLS03.MP4"},
                  {"A001C001_260815SL.MP4", "A001C001_260815SL.MP4"})

# ---- 场景20: 通用「代理」文件夹（无法推导源文件夹），全树唯一才配对 ----
m, f = run([
    (mk("A001C001_260815SL.MP4", 3840, 2160, 768, folder="A机"),),
    (mk("A001C001_260815SL.MP4", 3840, 2160, 768, folder="B机"),),
    (mk("A001C001_260815SLS03.MP4", 1920, 1080, 64, folder="代理"),),
    (mk("B001C001_260815AA.MP4", 3840, 2160, 700, folder="A机"),),
    (mk("B001C001_260815AAS03.MP4", 1920, 1080, 60, folder="代理"),),
], "场景20 通用代理文件夹：同名多卡不配对，唯一名配对")
all_ok &= expect(m, "场景20",
                  {"B001C001_260815AAS03.MP4"},
                  {"A001C001_260815SL.MP4", "A001C001_260815SL.MP4",
                   "B001C001_260815AA.MP4", "A001C001_260815SLS03.MP4"})

# ---- 场景21: 嵌套代理文件夹 X-代理/REEL_xxx（A机/B机 实测布局）----
m, f = run([
    (mk("A_0003C001H260904_091828GH_CANON.MP4", 3840, 2160, 9000, folder="A机/REEL_0003"),),
    (mk("A_0003C002H260904_092436NV_CANON.MP4", 3840, 2160, 9000, folder="A机/REEL_0003"),),
    (mk("A_0003C001H260904_091828GH_CANON.mp4", 1920, 1080, 26, folder="A机-代理/REEL_0003"),),
    (mk("A_0003C002H260904_092436NV_CANON.mp4", 1920, 1080, 41, folder="A机-代理/REEL_0003"),),
], "场景21 嵌套代理文件夹 X-代理/REEL_xxx")
all_ok &= expect(m, "场景21",
                  {"A_0003C001H260904_091828GH_CANON.mp4", "A_0003C002H260904_092436NV_CANON.mp4"},
                  {"A_0003C001H260904_091828GH_CANON.MP4", "A_0003C002H260904_092436NV_CANON.MP4"})

# ---- 场景22: 非镜像结构（源 Card1+Card2，代理只转 Card2——Action6 实测布局）----
m, f = run([
    (mk("DJI_20260904091745_0001_D_A001.MP4", 3840, 2160, 800, folder="Action6/Card1"),),
    (mk("DJI_20260904091745_0002_D_A001.MP4", 3840, 2160, 810, folder="Action6/Card1"),),
    (mk("DJI_20260904091745_0003_D_B001.MP4", 3840, 2160, 820, folder="Action6/Card2"),),
    (mk("DJI_20260904091745_0001_D_A001.mp4", 1920, 1080, 70, folder="Action6-代理/Card2"),),
    (mk("DJI_20260904091745_0003_D_B001.mp4", 1920, 1080, 71, folder="Action6-代理/Card2"),),
], "场景22 非镜像结构（源Card1/2，代理只Card2）")
all_ok &= expect(m, "场景22",
                  {"DJI_20260904091745_0001_D_A001.mp4", "DJI_20260904091745_0003_D_B001.mp4"},
                  {"DJI_20260904091745_0001_D_A001.MP4", "DJI_20260904091745_0002_D_A001.MP4",
                   "DJI_20260904091745_0003_D_B001.MP4"})

# ---- 场景23: 源更深（Card2/CLIP），代理更浅（Card2）——外部摄像实测布局 ----
m, f = run([
    (mk("20260904_ZHT1258.MP4", 3840, 2160, 900, folder="外部摄像（时码不对）/Card2/CLIP"),),
    (mk("20260904_ZHT1259.MP4", 3840, 2160, 900, folder="外部摄像（时码不对）/Card2/CLIP"),),
    (mk("20260904_ZHT1258.mp4", 1920, 1080, 30, folder="外部摄像（时码不对）-代理/Card2"),),
    (mk("20260904_ZHT1259.mp4", 1920, 1080, 31, folder="外部摄像（时码不对）-代理/Card2"),),
], "场景23 源更深Card2/CLIP，代理Card2")
all_ok &= expect(m, "场景23",
                  {"20260904_ZHT1258.mp4", "20260904_ZHT1259.mp4"},
                  {"20260904_ZHT1258.MP4", "20260904_ZHT1259.MP4"})

# ---- 场景24: S02 后缀（索尼 slog2 机内代理，灵活后缀）----
m, f = run([
    (mk("A_0003C001H260904_091828GH_CANON.MP4", 3840, 2160, 9000, folder="A机/REEL_0003"),),
    (mk("A_0003C001H260904_091828GH_CANONS02.mp4", 1920, 1080, 26, folder="A机-代理/REEL_0003"),),
], "场景24 S02 后缀灵活识别")
all_ok &= expect(m, "场景24", {"A_0003C001H260904_091828GH_CANONS02.mp4"},
                  {"A_0003C001H260904_091828GH_CANON.MP4"})

# ---- 场景25: 通用「代理」文件夹 + 唯一文件名匹配（non-mirrored 兜底）----
m, f = run([
    (mk("20260904_ZHT1434.MP4", 3840, 2160, 900, folder="外部摄像（时码不对）/Card2/CLIP"),),
    (mk("20260904_ZHT1434.mp4", 1920, 1080, 30, folder="代理"),),
], "场景25 通用代理文件夹 唯一文件名匹配")
all_ok &= expect(m, "场景25", {"20260904_ZHT1434.mp4"}, {"20260904_ZHT1434.MP4"})

# ---- 场景26: 连续编号不同素材不误判（C00003339182 vs 181 / c0329 vs c0328）----
m, f = run([
    (mk("C00003339182.MP4", 3840, 2160, 9000, folder="A机/REEL_0003"),),
    (mk("C00003339181.MP4", 3840, 2160, 9000, folder="A机/REEL_0003"),),
    (mk("c0329.MP4", 1920, 1080, 300, folder="B机/REEL_0008"),),
    (mk("c0328.MP4", 1920, 1080, 300, folder="B机/REEL_0008"),),
], "场景26 连续编号不同素材不误判")
all_ok &= expect(m, "场景26", set(),
                  {"C00003339182.MP4", "C00003339181.MP4", "c0329.MP4", "c0328.MP4"})


# ---- 场景27: 数字续号不误判（c0001 vs c0001023，c0001是前缀但后缀纯数字）----
m, f = run([
    (mk("c0001.mp4", 3840, 2160, 9000, folder="A机/REEL_0003"),),
    (mk("c0001023.mp4", 1920, 1080, 300, folder="A机/REEL_0003"),),
], "场景27 数字续号c0001/c0001023不误判")
all_ok &= expect(m, "场景27", set(), {"c0001.mp4", "c0001023.mp4", "c0329.mp4", "c0328.mp4"})

# ---- 场景28: 同名不同时长，按"时长"决胜（通用代理文件夹，结构不分）----
m, f = run([
    (mk("c0001.MP4", 3840, 2160, 9000, folder="CardA", dur=200),),
    (mk("c0001.MP4", 3840, 2160, 9000, folder="CardB", dur=400),),
    (mk("c0001.mp4", 1920, 1080, 100, folder="代理", dur=200),),
], "场景28 同名不同时长，按时长归位")
all_ok &= expect(m, "场景28", {"c0001.mp4"}, {"c0001.MP4", "c0001.MP4"})
cA = [x for x in m if x.filename == "c0001.MP4" and x.full_path.endswith("CardA/c0001.MP4")][0]
cB = [x for x in m if x.filename == "c0001.MP4" and x.full_path.endswith("CardB/c0001.MP4")][0]
if cA.has_proxy and not cB.has_proxy:
    print("  ✓ 场景28 时长200的源被识别为原素材，400的未配")
else:
    print(f"  ✗ 场景28 归位错误: CardA={cA.has_proxy} CardB={cB.has_proxy}")
    all_ok = False

# ---- 场景29: 代理参数不一致 → 标出具体项（V57）----
# 29a: 260924 实测情形——源 mono 1ch / 代理 stereo 2ch，帧率都 50fps
m, f = run([
    (mk("A_0001C005H260924_124008I0_CANON.MP4", 3840, 2160, 768, folder="C机/REEL_0001", fps=50, ch=1),),
    (mk("A_0001C005H260924_124008I0_CANON_Proxy.MP4", 1920, 1080, 64,
        folder="C机-代理/REEL_0001", fps=50, ch=2),),
], "场景29a 声道1→2（mono→stereo，帧率一致）")
all_ok &= expect(m, "场景29a",
                  {"A_0001C005H260924_124008I0_CANON_Proxy.MP4"},
                  {"A_0001C005H260924_124008I0_CANON.MP4"})
src = [x for x in m if not x.is_proxy][0]
if src.proxy_param_mismatch and src.proxy_mismatch_detail == "声道1→2":
    print(f"  ✓ 场景29a 具体项正确: {src.proxy_mismatch_detail}")
else:
    print(f"  ✗ 场景29a 具体项错误: mismatch={src.proxy_param_mismatch} detail={src.proxy_mismatch_detail!r}")
    all_ok = False

# 29b: 帧率降级（源100fps / 代理50fps），声道一致 → 只标帧率
m, f = run([
    (mk("B001C001.MP4", 3840, 2160, 900, folder="B机/REEL_0002", fps=100, ch=2),),
    (mk("B001C001_Proxy.MP4", 1920, 1080, 70, folder="B机-代理/REEL_0002", fps=50, ch=2),),
], "场景29b 帧率100→50，声道一致")
all_ok &= expect(m, "场景29b", {"B001C001_Proxy.MP4"}, {"B001C001.MP4"})
src = [x for x in m if not x.is_proxy][0]
if src.proxy_param_mismatch and src.proxy_mismatch_detail == "帧率100→50":
    print(f"  ✓ 场景29b 具体项正确: {src.proxy_mismatch_detail}")
else:
    print(f"  ✗ 场景29b 具体项错误: mismatch={src.proxy_param_mismatch} detail={src.proxy_mismatch_detail!r}")
    all_ok = False

# 29c: 帧率 + 声道 同时不一致 → 两项都列出
m, f = run([
    (mk("C001C001.MP4", 3840, 2160, 900, folder="C机/REEL_0003", fps=50, ch=1),),
    (mk("C001C001_Proxy.MP4", 1920, 1080, 70, folder="C机-代理/REEL_0003", fps=25, ch=2),),
], "场景29c 帧率50→25 + 声道1→2")
src = [x for x in m if not x.is_proxy][0]
if src.proxy_param_mismatch and src.proxy_mismatch_detail == "帧率50→25、声道1→2":
    print(f"  ✓ 场景29c 具体项正确: {src.proxy_mismatch_detail}")
else:
    print(f"  ✗ 场景29c 具体项错误: mismatch={src.proxy_param_mismatch} detail={src.proxy_mismatch_detail!r}")
    all_ok = False

# ---- 场景30: 参数一致不标 + 徽章字号缩小（V57）----
m, f = run([
    (mk("D001C001.MP4", 3840, 2160, 900, folder="D机", fps=50, ch=2),),
    (mk("D001C001_Proxy.MP4", 1920, 1080, 70, folder="D机-代理", fps=50, ch=2),),
], "场景30 帧率/声道都一致（不应标不一致）")
src = [x for x in m if not x.is_proxy][0]
if src.has_proxy and not src.proxy_param_mismatch and not src.proxy_mismatch_detail:
    print("  ✓ 场景30 参数一致：未标不一致")
else:
    print(f"  ✗ 场景30 误标: has_proxy={src.has_proxy} mismatch={src.proxy_param_mismatch} "
          f"detail={src.proxy_mismatch_detail!r}")
    all_ok = False

# 徽章 HTML：字号必须小于文件名（简单模式文件名13→徽章10；详细模式11→8），并带上具体项
badge_simple = main.proxy_badge_html(src, 13)
badge_detail = main.proxy_badge_html(src, 11)
no_proxy = main.VideoMetadata()
no_proxy.has_proxy = False
_mm = main.VideoMetadata()
_mm.has_proxy = True
_mm.proxy_param_mismatch = True
_mm.proxy_mismatch_detail = "声道1→2"
mismatch_badge = main.proxy_badge_html(_mm, 13)
checks = [
    ('size="10"' in badge_simple, f"简单模式徽章字号=10: {badge_simple!r}"),
    ('size="8"' in badge_detail, f"详细模式徽章字号=8: {badge_detail!r}"),
    ('[另有Proxy代理]' in badge_simple, "一致时徽章文案"),
    (main.proxy_badge_html(no_proxy, 13) == "", "无代理时徽章为空"),
    ('【另有Proxy代理-参数不一致：声道1→2】' in mismatch_badge, "不一致徽章带具体项"),
]
for ok, desc in checks:
    print(f"  {'✓' if ok else '✗'} 场景30 {desc}")
    all_ok &= ok

# ---- 场景31: 多条音轨必须按"全部音轨声道合计"核验（V58 修复）----
# 31a: B机真实情形——源 8轨×1ch(首轨1，合计8)，代理 1轨×2ch(合计2)
#      旧逻辑只看首轨 → 误写"声道1→2"（看着像升级）；正确应为"声道8→2"（真降级）
m, f = run([
    (mk("B0017.MXF", 3840, 2160, 900, folder="B机/Card1", fps=50, ch=1, tch=8, tracks=8),),
    (mk("B0017.mp4", 1920, 1080, 70, folder="B机-代理/Card1", fps=50, ch=2, tch=2, tracks=1),),
], "场景31a B机 8轨mono(合计8) → 1轨stereo(合计2)")
all_ok &= expect(m, "场景31a", {"B0017.mp4"}, {"B0017.MXF"})
src = [x for x in m if not x.is_proxy][0]
if src.proxy_param_mismatch and src.proxy_mismatch_detail == "声道8→2":
    print(f"  ✓ 场景31a 合计声道正确: {src.proxy_mismatch_detail}（旧逻辑会误写 声道1→2）")
else:
    print(f"  ✗ 场景31a 错误: mismatch={src.proxy_param_mismatch} detail={src.proxy_mismatch_detail!r}（应为 声道8→2）")
    all_ok = False

# 31b: 首轨不同但合计相同 → 不应标不一致
#      源 8轨×1ch(合计8)，代理 4轨×2ch(合计8)；旧逻辑首轨 1 vs 2 会误报
m, f = run([
    (mk("B0100.MXF", 3840, 2160, 900, folder="B机/Card2", fps=50, ch=1, tch=8, tracks=8),),
    (mk("B0100.mp4", 1920, 1080, 70, folder="B机-代理/Card2", fps=50, ch=2, tch=8, tracks=4),),
], "场景31b 首轨1vs2 但合计都是8（不应标）")
src = [x for x in m if not x.is_proxy][0]
if src.has_proxy and not src.proxy_param_mismatch:
    print("  ✓ 场景31b 合计相同：未误标不一致（旧逻辑会误报 声道1→2）")
else:
    print(f"  ✗ 场景31b 误标: mismatch={src.proxy_param_mismatch} detail={src.proxy_mismatch_detail!r}")
    all_ok = False

# 31c: 260924 C机 情形——源 4轨×1ch(合计4)，代理 1轨×2ch(合计2) → 声道4→2
m, f = run([
    (mk("A_0001C005H260924_124008I0_CANON.MP4", 3840, 2160, 768,
        folder="C机/REEL_0001", fps=50, ch=1, tch=4, tracks=4),),
    (mk("A_0001C005H260924_124008I0_CANON_Proxy.MP4", 1920, 1080, 64,
        folder="C机-代理/REEL_0001", fps=50, ch=2, tch=2, tracks=1),),
], "场景31c 260924 C机 4轨mono(合计4) → 1轨stereo(合计2)")
src = [x for x in m if not x.is_proxy][0]
if src.proxy_param_mismatch and src.proxy_mismatch_detail == "声道4→2":
    print(f"  ✓ 场景31c 合计声道正确: {src.proxy_mismatch_detail}（旧逻辑会误写 声道1→2）")
else:
    print(f"  ✗ 场景31c 错误: mismatch={src.proxy_param_mismatch} detail={src.proxy_mismatch_detail!r}（应为 声道4→2）")
    all_ok = False

print(f"\n{'='*60}\n全部通过: {all_ok}")
