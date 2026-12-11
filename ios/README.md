# بر السعودية للآيفون

مصدر تطبيق خاص مبني على **CoMaps**، بمحرك خرائط وملاحة مفتوح المصدر. اخترت CoMaps بعد طلب أن تكون الخرائط والتوجيه بدون اشتراك. التطبيق الرسمي نفسه مجاني وفيه CarPlay وتحميل الخرائط للاستخدام بدون إنترنت. [CoMaps](https://www.comaps.app/) · [التنزيل على الآيفون](https://apps.apple.com/sa/app/comaps/id6747180809)

## تجربة مجانية على السيارة الآن

1. نزّل CoMaps وخريطة السعودية من **Download maps** قبل الخروج. حدّثها من شاشة التنزيلات.
2. افتح ملف `dist/Bar-Saudi-Demo.gpx` في «الملفات»، واضغط **مشاركة ← CoMaps**. يظهر أثر ردمية من الخريطة وعلامتا البداية والنهاية. تقدر تستخدمهما كنقطتين لتجربة حساب مسار السيارة من جديد. الأثر يجسّد الطريق المرسوم للمعاينة، وحالة الطريق لم تُختبر ميدانيًا. [استيراد GPX](https://www.comaps.app/support/how-to-import-a-gpx-kml-track/)
3. وأنت واقف، افصل بيانات الجوال واختبر المعاينة أو حساب مسار تعرفه، ثم افتح CoMaps على CarPlay. التوجيه في التطبيق الرسمي يستخدم قواعد CoMaps. خيار تجنب الطرق المعبّدة قد يفضّل طرقًا غير مناسبة للسيارة، لذلك راجع المسار كاملًا قبل استخدامه. [مزايا التوجيه](https://www.comaps.app/support/how-do-the-features-differ-from-those-of-organic-maps/) · [CarPlay](https://www.comaps.app/support/do-you-have-carplay-for-the-ios-version/)

## ماذا أُضيف إلى المصدر الخاص

- اسم «بر السعودية» وأيقونة خاصة ومعرّف تطبيق مستقل. حزمة البناء تستخدم CoMaps للعرض والبحث وتسجيل أثر الرحلة والتوجيه الصوتي.
- حد 35 مترًا عند اختيار طرق مرشحة تصل إلى نقاط مسار السيارة. أُضيف في مصدر محرك CoMaps ويحتاج اختبارًا داخل تطبيق iOS مبني.
- أداة `tools/prepare_map_data.py` تعلّم الطرق المستبعدة داخل نسخة محلية من بيانات OSM بوسم `motorcar=no` مع إبقاء هندسة الطريق في الخريطة. يشمل ذلك الردميات بلا وصف مناسب، والرمل، والطين، ومعابر المياه والبوابات المعلّمة. أداة تجهيز البيانات تفحص ما هو موسوم في الخريطة.

شرط السطح يحتاج خريطة `.mwm` مولّدة من البيانات التي مرّت على الأداة. تنزيل الخريطة الأسبوعية من CoMaps يعطي الخريطة الأصلية بقواعد CoMaps. توليد خريطة `.mwm` المخصصة ودمجها وتشغيل الملاحة عليها ما زالت غير متحققة.

## تجهيز مشروع Xcode

على Mac، جهّز اعتماديات CoMaps المجانية طبقًا [لدليل iOS في المصدر](https://codeberg.org/comaps/comaps/src/commit/28105cfb6ca610321815c34f1e61bc41e5a5525b/docs/INSTALL.md). استخدم نسخة نظيفة من المصدر ثم شغّل الخطوات التالية من مجلد «بر السعودية».

```sh
git clone --filter=blob:none https://codeberg.org/comaps/comaps.git comaps
git -C comaps checkout --detach 28105cfb6ca610321815c34f1e61bc41e5a5525b
git -C comaps submodule update --init --recursive --depth 1
python3 ios/prepare_comaps.py comaps
```

شغّل `./configure.sh` داخل `comaps`، وافتح `xcode/CoMaps.xcworkspace` في Xcode. اختر مخطط CoMaps وأضف فريقك إلى التطبيق وملحقه الصغير في **Signing & Capabilities**. إعداد المصدر الافتراضي يستخدم `com.salailab.barsaudi` ويمكن تغييره بـ `--bundle-id`. فريق Apple الشخصي المجاني يتيح تجربة الآيفون بتوقيع يدوم سبعة أيام. [حساب المطور الشخصي](https://developer.apple.com/help/account/basics/about-your-developer-account)

لنسخة CarPlay، استخدم `--carplay` من نسخة CoMaps نظيفة، مع فريق ومعرّف معتمدَين للملاحة من Apple. عضوية المطور الجديدة تكلف عادة 99 دولارًا سنويًا، والموافقة على CarPlay منفصلة. [صلاحية CarPlay](https://developer.apple.com/documentation/carplay/preparing-your-ios-app-for-carplay-development) · [رسوم العضوية](https://developer.apple.com/programs/)

لتجهيز بيانات خريطة خاصة، ثبّت `osmium` في بيئة بايثون مؤقتة، ثم مرّر مستخرجًا مناسبًا لمنطقة السعودية إلى `python3 tools/prepare_map_data.py region.osm.pbf region-bar.osm.pbf`. استخدم الملف الناتج في [مولّد خرائط CoMaps](https://codeberg.org/comaps/comaps/src/commit/28105cfb6ca610321815c34f1e61bc41e5a5525b/tools/python/maps_generator/README.md). تتجدد بيانات المصدر من [Geofabrik](https://download.geofabrik.de/asia/gcc-states.html). طبّق الأداة من جديد قبل توليد كل تحديث خاص.

جرى تطبيق تهيئة المصدر والتحقق من ملفاتها على Windows. خريطة المعاينة المبنية من OpenStreetMap، واختبار أداة استبعاد الطرق، جاهزان. لا يوجد ملف iOS موقّع، ولم يُختبر التطبيق الخاص على الآيفون أو شاشة السيارة.
