# Study Challenge AI

موقع لعبة يحوّل الملزمة إلى أسئلة اختيار من متعدد باللغتين العربية والإنجليزية معاً.

## المتطلبات
- Python 3.10+
- مفتاح OpenAI API مع تفعيل الفوترة/الرصيد المناسب في حساب API.

## التشغيل محلياً
1. فك ضغط الملف.
2. افتح Terminal داخل مجلد المشروع.
3. أنشئ بيئة وثبّت المكتبات:
   ```bash
   python -m venv .venv
   # Windows:
   .venv\\Scripts\\activate
   # macOS/Linux:
   source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. عيّن المفتاح كمتغير بيئة على الخادم:
   ```bash
   # macOS/Linux
   export OPENAI_API_KEY="YOUR_API_KEY"
   # PowerShell
   $env:OPENAI_API_KEY="YOUR_API_KEY"
   ```
   لا تضع المفتاح في index.html ولا تشاركه مع أحد.
5. شغّل:
   ```bash
   uvicorn main:app --reload
   ```
6. افتح: http://127.0.0.1:8000

## الملفات المدعومة
PDF, DOCX, PPTX, TXT, MD. الحد الأقصى 50MB.
للمستندات والصور المضمنة داخل عروض PowerPoint، قد تحتاجين إلى تحويل العرض إلى PDF إذا كانت المعلومات المهمة على شكل صور أو مخططات.

## النشر
هذا مشروع واجهة + خادم Python. لا يكفي فتح ملف HTML مباشرة؛ يجب نشر الخادم على استضافة تدعم Python/ASGI، وإضافة OPENAI_API_KEY كـ Secret/Environment Variable في إعدادات الاستضافة.
