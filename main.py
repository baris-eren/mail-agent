import imaplib
import smtplib
import email
import time
import sys
from datetime import datetime
from email.mime.text import MIMEText
from email.header import decode_header
from src.llm_client import OllamaClient, create_client
from src.stock_manager import StockManager, load_stock_manager
from src.customer_manager import load_customer_manager

# --- E-POSTA YAPILANDIRMASI ---
EMAIL_USER = "baris.eren4959@gmail.com" 
EMAIL_PASS = "xxxx xxxx xxxx xxxx"  # Google Uygulama Şifresi
IMAP_SERVER = "imap.gmail.com"
SMTP_SERVER = "smtp.gmail.com"
CHECK_INTERVAL = 30  # Saniye bazında kontrol aralığı

def print_banner():
    banner = """
╔══════════════════════════════════════════════════════════════╗
║     🏭 BEYÇELİK Sac Ticaret - Otomatik Yanıt Sistemi         ║
║                Powered by Ollama & Eren Boylu                ║
╚══════════════════════════════════════════════════════════════╝
    """
    print(banner)

def send_email_reply(to_email, subject, body):
    msg = MIMEText(body)
    msg['Subject'] = f"Re: {subject}"
    msg['From'] = EMAIL_USER
    msg['To'] = to_email
    try:
        with smtplib.SMTP_SSL(SMTP_SERVER, 465) as server:
            server.login(EMAIL_USER, EMAIL_PASS)
            server.send_message(msg)
        print(f"✅ Yanıt gönderildi: {to_email}")
    except Exception as e:
        print(f"❌ Mail gönderme hatası: {e}")

def get_email_body(msg):
    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain":
                body = part.get_payload(decode=True).decode(errors='ignore')
                break
    else:
        body = msg.get_payload(decode=True).decode(errors='ignore')
    return body

def process_customer_email(customer_email: str, sender_address: str, llm_client: OllamaClient, stock_manager: StockManager, customer_manager) -> str:
    """Müşteri e-postasını analiz eder, GEÇMİŞİ KONTROL EDER ve yanıt üretir."""
    inventory_data = stock_manager.get_inventory_json()
    
    # 1. Müşterinin geçmişini çek
    history_context = customer_manager.get_customer_history(sender_address)

    # 2. Sistem Promptunu Güncelle (Hafıza ekle)
    system_prompt = f"""Sen Beyçelik firmasının profesyonel satış temsilcisisin. 
Aşağıdaki envanter verisini ve MÜŞTERİ GEÇMİŞİNİ kullanarak yanıt ver.

ENVANTER:
{inventory_data}

MÜŞTERİ İLE GEÇMİŞ KONUŞMALAR:
{history_context}

KURALLAR:
1. Cevabına "Sayın müşterimiz," diye başla.
2. EĞER GEÇMİŞTE KONUŞULDUYSA: Buna atıfta bulun (Örn: "Daha önce görüştüğümüz üzere...", "Tekrar hoş geldiniz").
3. EĞER YENİ MÜŞTERİYSE: Tanışma dili kullan.
4. SADECE envanterdeki teknik verileri (Tonaj, Fiyat $, Yükleme Yeri) kullan.
5. Fiyatlar ton başınadır ve USD'dir.
6. Asla uydurma bilgi verme.
"""

    user_prompt = f"Müşteri mesajı:\n{customer_email}"
    print("⏳ LLM yanıt üretiyor (Hafızalı)...")
    return llm_client.generate_response(prompt=user_prompt, system_prompt=system_prompt)

def run_email_service():
    print_banner()
    today = datetime.now().strftime("%d-%b-%Y")
    print(f"🚀 Servis Aktif. {today} tarihli mailler taranıyor...")
    
    try:
        stock_manager = load_stock_manager()
        customer_manager = load_customer_manager() # Müşteri yöneticisi aktif
        
        llm_client = create_client(model="gpt-oss:120b-cloud")
        
        intents = ["fiyat", "ton", "sac", "plaka", "rulo", "galvaniz", "teklif", "stok", "usd"]

        while True:
            try:
                mail = imaplib.IMAP4_SSL(IMAP_SERVER)
                mail.login(EMAIL_USER, EMAIL_PASS)
                mail.select("inbox")
                
                search_criteria = f'(UNSEEN ON "{today}")'
                _, messages = mail.search(None, search_criteria)
                email_ids = messages[0].split()

                if email_ids:
                    print(f"📩 {len(email_ids)} yeni mesaj bulundu.")
                    for e_id in email_ids:
                        _, data = mail.fetch(e_id, '(RFC822)')
                        msg = email.message_from_bytes(data[0][1])
                        
                        # Gönderen adresini temizle
                        sender_header = msg.get("From")
                        sender_email = sender_header
                        if "<" in sender_header:
                            sender_email = sender_header.split("<")[1].strip(">")
                        
                        subject_header = decode_header(msg["Subject"])[0]
                        subject = subject_header[0]
                        if isinstance(subject, bytes):
                            subject = subject.decode(subject_header[1] or "utf-8")
                        
                        raw_body = get_email_body(msg)
                        content_lower = raw_body.lower()
                        
                        is_relevant = any(i in content_lower for i in intents)

                        if is_relevant:
                            print(f"📧 İşleniyor: {subject} | Kimden: {sender_email}")
                            
                            response = process_customer_email(
                                raw_body, 
                                sender_email, 
                                llm_client, 
                                stock_manager, 
                                customer_manager
                            )
                            
                            # Yanıtı gönder
                            send_email_reply(sender_header, subject, response)
                            
                            # Konuşmayı kaydet
                            print(f"💾 Konuşma kaydediliyor: {sender_email}")
                            customer_manager.add_interaction(sender_email, raw_body, response)
                            
                        else:
                            print(f"⏭️ Alakasız: {subject}")
                
                mail.logout()
            except Exception as e:
                print(f"⚠️ Hata: {e}")
            
            time.sleep(CHECK_INTERVAL)
    except KeyboardInterrupt:
        print("\n👋 Kapatılıyor...")

if __name__ == "__main__":
    if "--email" in sys.argv:
        run_email_service()
    else:
        print("❌ Hata: Lütfen '--email' parametresini kullanın.")