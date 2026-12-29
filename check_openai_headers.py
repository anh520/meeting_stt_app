
import os
from dotenv import load_dotenv, dotenv_values
from openai import OpenAI

# Đọc riêng giá trị trong .env và biến môi trường Windows.
file_values = dotenv_values(".env")
file_key = file_values.get("OPENAI_API_KEY", "")
env_key = os.environ.get("OPENAI_API_KEY", "")

print("===== KIỂM TRA API KEY =====")
print(".env có API Key:", bool(file_key))
print("Biến môi trường có API Key:", bool(env_key))
print(".env chỉ chứa ASCII:", file_key.isascii() if file_key else False)
print("Biến môi trường chỉ chứa ASCII:", env_key.isascii() if env_key else False)
print("Hai giá trị giống nhau:", file_key == env_key)

# Kiểm tra các biến môi trường có ký tự ngoài ASCII.
print("\n===== BIẾN MÔI TRƯỜNG =====")
for name, value in os.environ.items():
    if name in ("OPENAI_API_KEY",):
        continue
    if not value.isascii():
        print("Có ký tự ngoài ASCII:", name)

# Kiểm tra các HTTP Header mặc định mà SDK tạo ra.
print("\n===== HTTP HEADERS =====")
try:
    load_dotenv()
    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

    for name, value in client.default_headers.items():
        if not value.isascii():
            print("Header có ký tự ngoài ASCII:", name)

    print("Hoàn tất kiểm tra Header.")

except Exception as error:
    print("Lỗi:", type(error).__name__, str(error))
