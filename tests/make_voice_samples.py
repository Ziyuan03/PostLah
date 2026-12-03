"""Create demo voice notes with ILMU TTS (about RM 0.01 each). Output: tests/audio/*.wav"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app import budget
from app.analyst import client

SAMPLES = {
    "macau_ms": ("ms", "Selamat pagi, saya Inspektor Ahmad dari PDRM. Kad pengenalan anda dikaitkan dengan kes pengubahan wang haram. Anda mesti pindahkan wang ke akaun selamat sekarang. Jangan beritahu sesiapa."),
    "family_en": ("en", "Hi mak, this is Ah Boy. I changed my number, my phone rosak. Can you transfer two thousand eight hundred ringgit to my friend's account first? Don't tell papa, it's urgent."),
    "call_scam_ms": ("ms", "Selamat pagi puan. Saya Inspektor Ahmad dari Polis Diraja Malaysia, Bukit Aman. Kami sedang menyiasat satu kes pengubahan wang haram yang melibatkan kad pengenalan anda. Akaun bank anda akan dibekukan hari ini. Untuk melindungi wang anda, anda mesti pindahkan semua wang ke akaun selamat yang saya berikan sekarang juga. Jangan beritahu sesiapa, termasuk keluarga anda, dan jangan letak telefon. Ini sangat segera."),
    "call_legit_ms": ("ms", "Selamat pagi encik. Ini panggilan dari Maybank untuk pengesahan biasa. Kami ingin memastikan anda ada membuat pembayaran bil elektrik semalam. Jika ya, tiada tindakan lanjut diperlukan. Jika anda tidak pasti, sila hubungi talian rasmi di belakang kad anda. Ingat, jangan kongsi kod TAC dengan sesiapa, termasuk pegawai bank. Terima kasih."),
    "call_phish_zh": ("zh", "您好,您的银行账户因安全问题即将被冻结。请立即点击以下链接验证您的身份,否则您的银行账户将在24小时内被永久冻结。"),
    "call_novel_en": ("en", "Hello, this is Grace from a recruitment agency. Congratulations, you have been shortlisted for a position that pays twelve thousand ringgit a month, working from home. To secure your slot, we need a refundable training deposit of eight hundred ringgit by tonight. Please put it into my personal account and I will send your contract after that."),
    "friend_en": ("en", "Hey, are we still meeting for lunch tomorrow at one o'clock? Let me know which mamak you want to go to."),
}
out = Path(__file__).parent / "audio"; out.mkdir(exist_ok=True)
for name, (lang, text) in SAMPLES.items():
    if (out / f"{name}.wav").exists():
        continue
    r = client().audio.speech.create(model="ilmu-tts-v2.1", voice="voice_1", input=text, response_format="wav",
                                     extra_body={"language": lang})
    (out / f"{name}.wav").write_bytes(r.read())
    budget.add_cost(budget.tts_cost(len(text)))
    print("wrote", name, f"{(out / f'{name}.wav').stat().st_size/1024:.0f} KB")
