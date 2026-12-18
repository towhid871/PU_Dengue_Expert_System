"""English -> Bangla interface translation.
The app renders English HTML; when the session language is 'bn' the finished HTML is translated here:
exact text lookups, regex patterns for sentences that contain numbers, and a few phrase replacements.
<option> values are pinned to their original English text first, so forms always submit English values."""
import html, re

DISTRICTS_BN = {
 "Dhaka": "ঢাকা", "Faridpur": "ফরিদপুর", "Gazipur": "গাজীপুর", "Gopalganj": "গোপালগঞ্জ", "Kishoreganj": "কিশোরগঞ্জ",
 "Madaripur": "মাদারীপুর", "Manikganj": "মানিকগঞ্জ", "Munshiganj": "মুন্সীগঞ্জ", "Narayanganj": "নারায়ণগঞ্জ", "Narsingdi": "নরসিংদী",
 "Rajbari": "রাজবাড়ী", "Shariatpur": "শরীয়তপুর", "Tangail": "টাঙ্গাইল", "Bandarban": "বান্দরবান", "Brahmanbaria": "ব্রাহ্মণবাড়িয়া",
 "Chandpur": "চাঁদপুর", "Chattogram": "চট্টগ্রাম", "Cumilla": "কুমিল্লা", "Cox's Bazar": "কক্সবাজার", "Feni": "ফেনী",
 "Khagrachhari": "খাগড়াছড়ি", "Lakshmipur": "লক্ষ্মীপুর", "Noakhali": "নোয়াখালী", "Rangamati": "রাঙ্গামাটি", "Bogura": "বগুড়া",
 "Chapainawabganj": "চাঁপাইনবাবগঞ্জ", "Joypurhat": "জয়পুরহাট", "Naogaon": "নওগাঁ", "Natore": "নাটোর", "Pabna": "পাবনা",
 "Rajshahi": "রাজশাহী", "Sirajganj": "সিরাজগঞ্জ", "Bagerhat": "বাগেরহাট", "Chuadanga": "চুয়াডাঙ্গা", "Jashore": "যশোর",
 "Jhenaidah": "ঝিনাইদহ", "Khulna": "খুলনা", "Kushtia": "কুষ্টিয়া", "Magura": "মাগুরা", "Meherpur": "মেহেরপুর", "Narail": "নড়াইল",
 "Satkhira": "সাতক্ষীরা", "Barguna": "বরগুনা", "Barishal": "বরিশাল", "Bhola": "ভোলা", "Jhalokati": "ঝালকাঠি",
 "Patuakhali": "পটুয়াখালী", "Pirojpur": "পিরোজপুর", "Habiganj": "হবিগঞ্জ", "Moulvibazar": "মৌলভীবাজার", "Sunamganj": "সুনামগঞ্জ",
 "Sylhet": "সিলেট", "Dinajpur": "দিনাজপুর", "Gaibandha": "গাইবান্ধা", "Kurigram": "কুড়িগ্রাম", "Lalmonirhat": "লালমনিরহাট",
 "Nilphamari": "নীলফামারী", "Panchagarh": "পঞ্চগড়", "Rangpur": "রংপুর", "Thakurgaon": "ঠাকুরগাঁও", "Jamalpur": "জামালপুর",
 "Mymensingh": "ময়মনসিংহ", "Netrokona": "নেত্রকোণা", "Sherpur": "শেরপুর",
}

BN = {
 # ---- brand / navigation
 "PU Dengue Expert System": "পিইউ ডেঙ্গু এক্সপার্ট সিস্টেম", "Dengue Expert System": "ডেঙ্গু এক্সপার্ট সিস্টেম",
 "Presidency University": "প্রেসিডেন্সি ইউনিভার্সিটি", "Presidency University · Clinical decision-support report": "প্রেসিডেন্সি ইউনিভার্সিটি · ক্লিনিক্যাল সিদ্ধান্ত-সহায়ক প্রতিবেদন",
 "Dr. Dashboard": "ডা. ড্যাশবোর্ড", "New Prediction": "নতুন প্রেডিকশন", "Patients": "রোগীরা", "Prediction History": "প্রেডিকশনের ইতিহাস",
 "Insights": "বিশ্লেষণ", "Live Accuracy": "লাইভ নির্ভুলতা", "Surveillance": "নজরদারি", "Learning": "শিক্ষণ", "Dataset Manager": "ডেটাসেট ম্যানেজার",
 "Administrator": "অ্যাডমিনিস্ট্রেটর", "Doctor": "ডাক্তার", "Logout": "লগআউট", "Menu": "মেনু", "Toggle dark mode": "ডার্ক মোড",
 "Language": "ভাষা", "Clinical decision-support only. Always confirm with NS1 / IgM and clinical judgement.": "শুধু ক্লিনিক্যাল সিদ্ধান্ত-সহায়ক। সর্বদা NS1 / IgM ও ক্লিনিক্যাল বিচারবুদ্ধি দিয়ে নিশ্চিত করুন।",
 # ---- auth
 "Welcome back": "স্বাগতম", "Sign in to your doctor account.": "আপনার ডাক্তার অ্যাকাউন্টে সাইন ইন করুন।", "Email": "ইমেইল", "Password": "পাসওয়ার্ড",
 "Sign in": "সাইন ইন", "New doctor?": "নতুন ডাক্তার?", "Create an account": "অ্যাকাউন্ট খুলুন", "Doctor registration": "ডাক্তার নিবন্ধন",
 "Create your account to use the expert system.": "এক্সপার্ট সিস্টেম ব্যবহারের জন্য অ্যাকাউন্ট খুলুন।", "Full name": "পূর্ণ নাম",
 "Medical registration no. (optional)": "মেডিকেল নিবন্ধন নং (ঐচ্ছিক)", "Password (min 8)": "পাসওয়ার্ড (সর্বনিম্ন ৮)", "Confirm": "নিশ্চিত করুন",
 "Create account": "অ্যাকাউন্ট তৈরি করুন", "Already registered?": "আগেই নিবন্ধিত?", "Calibrated dengue risk,": "ক্যালিব্রেটেড ডেঙ্গু ঝুঁকি,",
 "at the point of care.": "চিকিৎসার ঠিক সেই মুহূর্তে।", "Random Forest, Logistic Regression & XGBoost": "Random Forest, Logistic Regression ও XGBoost",
 "Probability with Low / Moderate / High risk": "সম্ভাবনা (%) ও কম / মাঝারি / উচ্চ ঝুঁকি", "Learns from new data you import": "আপনার আমদানি করা নতুন ডেটা থেকে শেখে",
 "Patient-wise history & trends": "রোগীভিত্তিক ইতিহাস ও ট্রেন্ড", "Decision-support tool. Not a replacement for clinical diagnosis.": "সিদ্ধান্ত-সহায়ক টুল। ক্লিনিক্যাল রোগনির্ণয়ের বিকল্প নয়।",
 "Back to dashboard": "ড্যাশবোর্ডে ফিরুন", "Access denied": "প্রবেশাধিকার নেই", "Page not found": "পেজটি পাওয়া যায়নি",
 # ---- dashboard
 "Total patients": "মোট রোগী", "Positive predictions": "পজিটিভ প্রেডিকশন", "Negative predictions": "নেগেটিভ প্রেডিকশন", "Model selection": "মডেল নির্বাচন",
 "choose below ↓": "নিচে বেছে নিন ↓", "of all predictions": "সব প্রেডিকশনের", "New prediction": "নতুন প্রেডিকশন", "Active model:": "সক্রিয় মডেল:",
 "All models are trained on the same data. Your predictions use the selected one.": "সব মডেল একই ডেটায় প্রশিক্ষিত। আপনার প্রেডিকশনে নির্বাচিত মডেলটি ব্যবহৃত হবে।",
 "Recommended": "প্রস্তাবিত", "Not installed": "ইনস্টল করা নেই", "Sensitivity": "সংবেদনশীলতা (Sensitivity)", "Specificity": "নির্দিষ্টতা (Specificity)", "AUC": "AUC",
 "Ensemble of 400 decision trees - robust, handles non-linear patterns.": "৪০০টি ডিসিশন ট্রির সমন্বয়: শক্তিশালী, অরৈখিক প্যাটার্ন ধরতে পারে।",
 "Linear model - simple, fast and easily explainable.": "রৈখিক মডেল: সহজ, দ্রুত ও সহজে ব্যাখ্যাযোগ্য।",
 "Gradient boosting - each tree corrects the previous one's errors.": "গ্রেডিয়েন্ট বুস্টিং: প্রতিটি ট্রি আগেরটির ভুল শোধরায়।",
 "Average of all models - most stable; flags cases where models disagree.": "সব মডেলের গড়: সবচেয়ে স্থিতিশীল; মডেলগুলো একমত না হলে চিহ্নিত করে।",
 "Predictions · last 14 days": "প্রেডিকশন · গত ১৪ দিন", "Positive": "পজিটিভ", "Negative": "নেগেটিভ", "Risk distribution": "ঝুঁকির বিন্যাস", "Low:": "কম:", "Moderate:": "মাঝারি:", "High:": "উচ্চ:",
 "Recent predictions": "সাম্প্রতিক প্রেডিকশন", "View all": "সব দেখুন", "Patient ID": "রোগীর আইডি", "Name": "নাম", "Probability": "সম্ভাবনা", "Result": "ফলাফল", "Risk": "ঝুঁকি", "When": "কখন",
 "High-risk alerts": "উচ্চ ঝুঁকির সতর্কতা", "No high-risk cases.": "কোনো উচ্চ ঝুঁকির কেস নেই।", "No predictions yet. Make your first one!": "এখনো কোনো প্রেডিকশন নেই। প্রথমটি করুন!",
 "Platelet trend alerts": "প্লাটিলেট ট্রেন্ড সতর্কতা", "last 14 days": "গত ১৪ দিন", "No platelet alerts. Falling counts or values below 100,000/µL will appear here.": "কোনো প্লাটিলেট সতর্কতা নেই। কমতে থাকা বা ১,০০,০০০/µL-এর নিচের মান এখানে দেখা যাবে।",
 "Live accuracy": "লাইভ নির্ভুলতা", "Details": "বিস্তারিত", "Confirmed cases": "নিশ্চিত কেস", "Accuracy": "নির্ভুলতা", "Missed (FN)": "মিস হওয়া (FN)",
 "No confirmed results yet. Record the NS1 / IgM / PCR result on a prediction to measure real accuracy.": "এখনো কোনো নিশ্চিত ফলাফল নেই। বাস্তব নির্ভুলতা মাপতে প্রেডিকশনে NS1 / IgM / PCR ফলাফল লিখুন।",
 "Learning & dataset": "শিক্ষণ ও ডেটাসেট", "Import data": "ডেটা আমদানি", "Training records": "প্রশিক্ষণ রেকর্ড", "Positive / Negative": "পজিটিভ / নেগেটিভ", "Added from uploads": "আপলোড থেকে যোগ হয়েছে",
 "Models trained on": "মডেল প্রশিক্ষিত হয়েছে", "Last trained": "সর্বশেষ প্রশিক্ষণ", "Models are up to date with the dataset": "মডেলগুলো ডেটাসেটের সাথে হালনাগাদ আছে",
 "Update Learning": "শিক্ষণ হালনাগাদ করুন", "Reset to Original Dataset": "মূল ডেটাসেটে ফিরে যান",
 "Models learn from the training dataset. New data is added in Dataset Manager, then learning is updated here.": "মডেলগুলো প্রশিক্ষণ ডেটাসেট থেকে শেখে। নতুন ডেটা ডেটাসেট ম্যানেজারে যোগ করে এখানে শিক্ষণ হালনাগাদ করুন।",
 "Only the administrator can retrain or reset. You can still upload data for review.": "শুধু অ্যাডমিনিস্ট্রেটর পুনঃপ্রশিক্ষণ বা রিসেট করতে পারেন। আপনি রিভিউয়ের জন্য ডেটা আপলোড করতে পারেন।",
 "Updating learning": "শিক্ষণ হালনাগাদ হচ্ছে", "Starting...": "শুরু হচ্ছে...", "Continue": "চালিয়ে যান", "Learning updated": "শিক্ষণ হালনাগাদ হয়েছে", "Update failed": "হালনাগাদ ব্যর্থ হয়েছে",
 # ---- prediction form
 "New Dengue Prediction": "নতুন ডেঙ্গু প্রেডিকশন", "Patient clinical data": "রোগীর ক্লিনিক্যাল তথ্য", "Lab values in cells/µL. Fields marked * are required.": "ল্যাব মান cells/µL এককে। * চিহ্নিত ঘর আবশ্যক।",
 "Model": "মডেল", "Patient": "রোগী", "New patient": "নতুন রোগী", "Existing patient (follow-up)": "পুরোনো রোগী (ফলো-আপ)", "Patient ID *": "রোগীর আইডি *", "Patient name *": "রোগীর নাম *",
 "Age (years) *": "বয়স (বছর) *", "Gender *": "লিঙ্গ *", "Select": "বাছাই করুন", "Male": "পুরুষ", "Female": "মহিলা", "A new Patient ID (e.g.": "নতুন রোগীর আইডি (যেমন",
 ") is generated automatically for new patients.": ") নতুন রোগীর জন্য স্বয়ংক্রিয়ভাবে তৈরি হয়।", "District (optional)": "জেলা (ঐচ্ছিক)", "Not specified": "উল্লেখ নেই", "Used only for area-wise surveillance.": "শুধু এলাকাভিত্তিক নজরদারির জন্য ব্যবহৃত হয়।",
 "Laboratory (CBC)": "ল্যাবরেটরি (CBC)", "Platelet count (/µL) *": "প্লাটিলেট কাউন্ট (/µL) *", "WBC count (/µL) *": "WBC কাউন্ট (/µL) *", "Symptoms": "উপসর্গ", "Fever duration (days) *": "জ্বরের সময়কাল (দিন) *",
 "Fever": "জ্বর", "Headache": "মাথাব্যথা", "Muscle pain": "মাংসপেশিতে ব্যথা", "Skin rash": "ত্বকে র‍্যাশ", "Vomiting": "বমি", "Predict dengue probability": "ডেঙ্গুর সম্ভাবনা নির্ণয় করুন",
 "Platelet count": "প্লাটিলেট কাউন্ট", "WBC count": "WBC কাউন্ট", "Age": "বয়স", "Gender": "লিঙ্গ", "Type or pick a patient ID": "রোগীর আইডি লিখুন বা বাছুন",
 # ---- result
 "Prediction Result": "প্রেডিকশনের ফলাফল", "Dengue infection probability": "ডেঙ্গু সংক্রমণের সম্ভাবনা", "Uncertain": "অনিশ্চিত", "Uncertain only": "শুধু অনিশ্চিত",
 "Low <30% · Moderate 30–70% · High ≥70%": "কম <৩০% · মাঝারি ৩০–৭০% · উচ্চ ≥৭০%", "Model comparison": "মডেল তুলনা", "used": "ব্যবহৃত", "High risk": "উচ্চ ঝুঁকি",
 "Low confidence: please review manually": "কম আস্থা: অনুগ্রহ করে নিজে পর্যালোচনা করুন", "The models disagree or the lab values point in opposite directions. Do not rely on this estimate alone.": "মডেলগুলো একমত নয় বা ল্যাব মান পরস্পরবিরোধী। শুধু এই অনুমানের ওপর নির্ভর করবেন না।",
 "Low confidence: models disagree or lab values conflict": "কম আস্থা: মডেলগুলো একমত নয় বা ল্যাব মান পরস্পরবিরোধী", "Low confidence: review manually": "কম আস্থা: নিজে পর্যালোচনা করুন",
 "Clinical warnings": "ক্লিনিক্যাল সতর্কতা", "Platelet / WBC trend alerts": "প্লাটিলেট / WBC ট্রেন্ড সতর্কতা", "Trend alerts": "ট্রেন্ড সতর্কতা", "Alerts from the latest visit": "সর্বশেষ ভিজিটের সতর্কতা",
 "Why this estimate?": "এই অনুমান কেন?", "Calculating…": "হিসাব চলছে…", "How much each input moved the model's estimate compared with a typical non-dengue patient (percentage points). It explains the model's reasoning, not the disease.": "একজন সাধারণ ডেঙ্গুমুক্ত রোগীর তুলনায় প্রতিটি ইনপুট মডেলের অনুমানকে কতটা সরিয়েছে (শতাংশ পয়েন্টে)। এটি মডেলের যুক্তি ব্যাখ্যা করে, রোগের নয়।",
 "What-if simulator": "যদি-তবে সিমুলেটর", "Platelet count:": "প্লাটিলেট কাউন্ট:", "WBC count:": "WBC কাউন্ট:", "Fever duration:": "জ্বরের সময়কাল:", "day(s)": "দিন", "Reset to actual values": "আসল মানে ফিরুন",
 "Estimated probability": "আনুমানিক সম্ভাবনা", "Simulation only: nothing is saved. It uses the same model as this result.": "শুধু সিমুলেশন: কিছু সংরক্ষিত হয় না। এই ফলাফলের মডেলটিই ব্যবহৃত হয়।",
 "Inputs": "ইনপুট", "Fever days": "জ্বরের দিন", "Confirmed laboratory result": "নিশ্চিত ল্যাবরেটরি ফলাফল", "Prediction matched": "প্রেডিকশন মিলেছে", "Prediction differed": "প্রেডিকশন মেলেনি",
 "Confirmed result": "নিশ্চিত ফলাফল", "Test used": "ব্যবহৃত টেস্ট", "Select…": "বাছাই করুন…", "Save confirmed result": "নিশ্চিত ফলাফল সংরক্ষণ", "Remove confirmation": "নিশ্চিতকরণ মুছুন",
 "Confirmed results show how accurate the system really is (Live Accuracy) and can be added to the training data.": "নিশ্চিত ফলাফল সিস্টেম বাস্তবে কতটা নির্ভুল তা দেখায় (লাইভ নির্ভুলতা) এবং প্রশিক্ষণ ডেটায় যোগ করা যায়।",
 "Print report": "রিপোর্ট প্রিন্ট", "Patient records": "রোগীর রেকর্ড", "Follow-up prediction": "ফলো-আপ প্রেডিকশন", "Model estimate:": "মডেলের অনুমান:",
 # ---- history / patients
 "Search patient name or Patient ID…": "রোগীর নাম বা আইডি খুঁজুন…", "Search by patient name or Patient ID…": "রোগীর নাম বা আইডি দিয়ে খুঁজুন…", "Result: All": "ফলাফল: সব", "Risk: All": "ঝুঁকি: সব",
 "Gender: All": "লিঙ্গ: সব", "Latest risk: All": "সর্বশেষ ঝুঁকি: সব", "Filters": "ফিল্টার", "Export CSV": "CSV এক্সপোর্ট", "Apply filters": "ফিল্টার প্রয়োগ", "Reset": "রিসেট", "Clear all": "সব মুছুন",
 "Any": "যেকোনো", "Low": "কম", "Moderate": "মাঝারি", "High": "উচ্চ", "Lab confirmation": "ল্যাব নিশ্চিতকরণ", "Awaiting confirmation": "নিশ্চিতকরণের অপেক্ষায়", "District": "জেলা", "From date": "শুরুর তারিখ", "To date": "শেষ তারিখ",
 "Platelet": "প্লাটিলেট", "WBC": "WBC", "Date": "তারিখ", "Confirmed": "নিশ্চিত", "Confidence": "আস্থা", "Latest result": "সর্বশেষ ফলাফল", "Latest age": "সর্বশেষ বয়স", "Latest probability": "সর্বশেষ সম্ভাবনা",
 "Latest probability %": "সর্বশেষ সম্ভাবনা %", "Probability %": "সম্ভাবনা %", "Min. visits": "ন্যূনতম ভিজিট", "Registered from": "নিবন্ধনের শুরু", "Registered to": "নিবন্ধনের শেষ", "Registered": "নিবন্ধিত",
 "Visits": "ভিজিট", "Last visit": "সর্বশেষ ভিজিট", "Min": "ন্যূনতম", "Max": "সর্বোচ্চ", "No predictions match your filters.": "ফিল্টারের সাথে কোনো প্রেডিকশন মেলেনি।", "No patients match your filters.": "ফিল্টারের সাথে কোনো রোগী মেলেনি।",
 "Rows": "সারি", "First": "প্রথম", "Previous": "আগের", "Next": "পরের", "Last": "শেষ", "Pagination": "পৃষ্ঠা সংখ্যা", "Showing": "দেখানো হচ্ছে", "of": "মোট", "records": "টি রেকর্ড", "No records": "কোনো রেকর্ড নেই",
 "Patient record": "রোগীর রেকর্ড", "Prediction records": "প্রেডিকশন রেকর্ড", "Probability trend (%)": "সম্ভাবনার ট্রেন্ড (%)", "Platelet count (/µL)": "প্লাটিলেট কাউন্ট (/µL)", "Details": "বিস্তারিত",
 "New": "নতুন", "Positive %": "পজিটিভ %",
 # ---- live accuracy
 "Sensitivity": "সংবেদনশীলতা (Sensitivity)", "Missed cases (FN)": "মিস হওয়া কেস (FN)", "Confusion matrix": "কনফিউশন ম্যাট্রিক্স", "Lab: Positive": "ল্যাব: পজিটিভ", "Lab: Negative": "ল্যাব: নেগেটিভ",
 "Predicted Positive": "প্রেডিকশন পজিটিভ", "Predicted Negative": "প্রেডিকশন নেগেটিভ", "Precision (PPV)": "নির্ভুলতা (PPV)", "Each model on the same confirmed cases": "একই নিশ্চিত কেসে প্রতিটি মডেল", "Cases": "কেস",
 "Each model's own prediction at the time is compared with the laboratory result.": "প্রতিটি মডেলের সে সময়ের নিজস্ব প্রেডিকশন ল্যাব ফলাফলের সাথে তুলনা করা হয়।",
 "Missed cases (predicted Negative, lab Positive)": "মিস হওয়া কেস (প্রেডিকশন নেগেটিভ, ল্যাব পজিটিভ)", "Feed confirmed cases back into learning": "নিশ্চিত কেস আবার শিক্ষণে ফেরত পাঠান",
 "Send your laboratory-confirmed cases to the Dataset Manager. They are validated and de-duplicated like any upload; an administrator approves them before the models learn from them.": "আপনার ল্যাবে নিশ্চিত কেসগুলো ডেটাসেট ম্যানেজারে পাঠান। অন্য আপলোডের মতো এগুলো যাচাই ও ডুপ্লিকেট-মুক্ত হয়; মডেল শেখার আগে অ্যাডমিনিস্ট্রেটর অনুমোদন দেন।",
 "Send to Dataset Manager": "ডেটাসেট ম্যানেজারে পাঠান", "Confirmed predictions": "নিশ্চিত প্রেডিকশন", "Predicted": "প্রেডিকশন", "Lab result": "ল্যাব ফলাফল", "Test": "টেস্ট", "Confirmed on": "নিশ্চিত করার তারিখ",
 "Match": "মিলেছে", "Mismatch": "মেলেনি", "Awaiting": "অপেক্ষায়", "needs confirmed positives": "নিশ্চিত পজিটিভ দরকার", "needs confirmed negatives": "নিশ্চিত নেগেটিভ দরকার",
 "No confirmed results yet.": "এখনো কোনো নিশ্চিত ফলাফল নেই।", "Open a prediction and record the NS1 / IgM / PCR result. Accuracy is then measured on real outcomes.": "একটি প্রেডিকশন খুলে NS1 / IgM / PCR ফলাফল লিখুন। তখন বাস্তব ফলাফলের ওপর নির্ভুলতা মাপা হবে।",
 # ---- surveillance
 "District Surveillance": "জেলাভিত্তিক নজরদারি", "Anonymous aggregate counts from all doctors using the system": "সিস্টেম ব্যবহারকারী সব ডাক্তারের নামহীন সামষ্টিক গণনা", "7 days": "৭ দিন", "30 days": "৩০ দিন", "90 days": "৯০ দিন", "1 year": "১ বছর",
 "Predictions": "প্রেডিকশন", "Predicted positive": "প্রেডিকশন পজিটিভ", "Districts reporting": "রিপোর্টকারী জেলা", "with a district recorded": "জেলা লেখা আছে এমন", "No district recorded": "জেলা লেখা নেই", "excluded from the map tables": "জেলা-তালিকা থেকে বাদ",
 "Weekly predictions (last 12 weeks)": "সাপ্তাহিক প্রেডিকশন (গত ১২ সপ্তাহ)", "Top districts by predicted positives": "প্রেডিকশন পজিটিভ অনুযায়ী শীর্ষ জেলা", "By division": "বিভাগ অনুযায়ী", "Division": "বিভাগ", "All districts": "সব জেলা",
 "High risk": "উচ্চ ঝুঁকি", "Lab-confirmed +": "ল্যাব-নিশ্চিত +", "Last 7 d vs prev 7 d": "গত ৭ দিন বনাম আগের ৭ দিন", "Signal": "সংকেত", "Hotspot": "হটস্পট",
 "No district data in this period.": "এই সময়ে কোনো জেলার তথ্য নেই।", "Select the patient's district in the New Prediction form to build the area-wise picture.": "এলাকাভিত্তিক চিত্র পেতে নতুন প্রেডিকশন ফর্মে রোগীর জেলা বাছুন।",
 "“Hotspot” is an indicative signal: at least 5 predictions, 60% or more predicted positive, and the last 7 days not lower than the previous 7. These are model predictions from this system, not confirmed cases; lab-confirmed positives are shown where doctors recorded them. Not an official surveillance figure.": "“হটস্পট” একটি ইঙ্গিতমাত্র: অন্তত ৫টি প্রেডিকশন, ৬০% বা বেশি পজিটিভ এবং গত ৭ দিন আগের ৭ দিনের চেয়ে কম নয়। এগুলো এই সিস্টেমের মডেলের প্রেডিকশন, নিশ্চিত কেস নয়; ডাক্তার লিখে রাখলে ল্যাব-নিশ্চিত পজিটিভ দেখানো হয়। সরকারি নজরদারির পরিসংখ্যান নয়।",
 # ---- dataset manager
 "Import data (CSV / Excel)": "ডেটা আমদানি (CSV / Excel)", "Drop a file here or click to browse": "ফাইল এখানে ছাড়ুন বা ক্লিক করে বাছুন", ".csv or .xlsx · max 10 MB": ".csv বা .xlsx · সর্বোচ্চ ১০ MB",
 "Download CSV template": "CSV টেমপ্লেট নামান", "Excel template": "Excel টেমপ্লেট", "See required format ↓": "প্রয়োজনীয় ফরম্যাট দেখুন ↓", "Upload & validate": "আপলোড ও যাচাই",
 "Current learning": "বর্তমান শিক্ষণ", "Pos / Neg": "পজিটিভ / নেগেটিভ", "From uploads": "আপলোড থেকে", "Active version": "সক্রিয় ভার্সন", "Models up to date": "মডেল হালনাগাদ আছে", "Rollback": "রোলব্যাক", "Previous versions": "আগের ভার্সন",
 "Required file format": "প্রয়োজনীয় ফাইল ফরম্যাট", "One row per patient. The first row must be the column headers, exactly like the example below. The 4 example rows are samples only: delete them and add your real data.": "প্রতি সারিতে একজন রোগী। প্রথম সারি অবশ্যই কলামের হেডার, নিচের উদাহরণের মতো। ৪টি নমুনা সারি শুধু উদাহরণ: সেগুলো মুছে আপনার আসল ডেটা দিন।",
 "Column header": "কলামের হেডার", "Required": "আবশ্যক", "Optional": "ঐচ্ছিক", "Meaning": "মানে", "Allowed values": "গ্রহণযোগ্য মান", "Example": "উদাহরণ", "Upload history": "আপলোডের ইতিহাস", "File": "ফাইল", "By": "যিনি দিয়েছেন", "Valid": "বৈধ", "Invalid": "অবৈধ",
 "Duplicates": "ডুপ্লিকেট", "Status": "অবস্থা", "Uploaded": "আপলোড হয়েছে", "No uploads yet.": "এখনো কোনো আপলোড নেই।", "Staged": "অপেক্ষমাণ", "Merged": "মার্জ হয়েছে", "Discarded": "বাতিল", "Reverted": "ফেরত",
 "Outcome must be the confirmed diagnosis": "Outcome হতে হবে নিশ্চিত রোগনির্ণয়", "Rows in file": "ফাইলের সারি", "Duplicates / conflicts": "ডুপ্লিকেট / সংঘাত", "New usable records": "নতুন ব্যবহারযোগ্য রেকর্ড",
 "External validation of current models": "বর্তমান মডেলের বহিঃযাচাই (External validation)", "Preview of new records": "নতুন রেকর্ডের প্রিভিউ", "Discard": "বাতিল", "Back": "ফিরুন", "Row": "সারি", "Reason": "কারণ",
 "Uploads are validated, de-duplicated and tested against the current models first. Nothing changes the models until an administrator merges the data and clicks": "আপলোড আগে যাচাই, ডুপ্লিকেট-মুক্ত ও বর্তমান মডেলে পরীক্ষা করা হয়। অ্যাডমিনিস্ট্রেটর ডেটা মার্জ করে ক্লিক না করা পর্যন্ত মডেল বদলায় না:",
 "Allowed": "গ্রহণযোগ্য",
 # ---- column guide
 "Patient sex": "রোগীর লিঙ্গ", "Age in years": "বছরে বয়স", "Platelets per µL (not in thousands)": "প্রতি µL-এ প্লাটিলেট (হাজারে নয়)", "White blood cells per µL": "প্রতি µL-এ শ্বেত রক্তকণিকা", "Fever present?": "জ্বর আছে?",
 "Days of fever (0 if no fever)": "জ্বরের দিন (জ্বর না থাকলে ০)", "Headache present?": "মাথাব্যথা আছে?", "Muscle pain present?": "মাংসপেশিতে ব্যথা আছে?", "Skin rash present?": "ত্বকে র‍্যাশ আছে?", "Vomiting present?": "বমি আছে?",
 "Laboratory-CONFIRMED dengue result (NS1 / IgM / PCR), not a guess": "ল্যাবে নিশ্চিত ডেঙ্গু ফলাফল (NS1 / IgM / PCR), অনুমান নয়", "Area / district (optional, not used by the models)": "এলাকা / জেলা (ঐচ্ছিক, মডেল ব্যবহার করে না)",
 "Male / Female": "Male / Female", "Yes / No": "Yes / No", "Any text": "যেকোনো লেখা", "Yes": "হ্যাঁ", "No": "না", "Other": "অন্যান্য",
 # ---- report
 "Print / Save as PDF": "প্রিন্ট / PDF হিসেবে সংরক্ষণ", "Back to result": "ফলাফলে ফিরুন", "Clinical inputs": "ক্লিনিক্যাল ইনপুট", "Prediction": "প্রেডিকশন", "Model used": "ব্যবহৃত মডেল", "Laboratory confirmation": "ল্যাবরেটরি নিশ্চিতকরণ",
 "Age / Gender": "বয়স / লিঙ্গ", "Doctor's signature": "ডাক্তারের স্বাক্ষর", "Generated by PU Dengue Expert System, Presidency University. This estimate is a decision-support aid and does not replace clinical judgement or laboratory confirmation (NS1 / IgM / PCR).": "পিইউ ডেঙ্গু এক্সপার্ট সিস্টেম, প্রেসিডেন্সি ইউনিভার্সিটি দ্বারা তৈরি। এই অনুমান সিদ্ধান্ত-সহায়ক মাত্র; ক্লিনিক্যাল বিচারবুদ্ধি বা ল্যাবরেটরি নিশ্চিতকরণ (NS1 / IgM / PCR)-এর বিকল্প নয়।",
 # ---- clinical warnings (generated by the predictor)
 "Confirm with NS1 antigen / dengue serology and follow national dengue management guidelines.": "NS1 অ্যান্টিজেন / ডেঙ্গু সেরোলজি দিয়ে নিশ্চিত করুন এবং জাতীয় ডেঙ্গু ব্যবস্থাপনা নির্দেশিকা অনুসরণ করুন।",
 "Decision-support tool only: it does not replace clinical judgement or laboratory confirmation.": "শুধু সিদ্ধান্ত-সহায়ক টুল: ক্লিনিক্যাল বিচারবুদ্ধি বা ল্যাবরেটরি নিশ্চিতকরণের বিকল্প নয়।",
 "A negative model result does NOT rule out dengue. Confirm with NS1 / IgM / PCR if clinical suspicion persists, especially in the first 5 days.": "মডেলের নেগেটিভ ফল ডেঙ্গু বাদ দেয় না। সন্দেহ থাকলে, বিশেষ করে প্রথম ৫ দিনে, NS1 / IgM / PCR দিয়ে নিশ্চিত করুন।",
 "Platelet count below 50,000/µL: significant thrombocytopenia. Close monitoring / admission assessment advised.": "প্লাটিলেট ৫০,০০০/µL-এর নিচে: উল্লেখযোগ্য থ্রম্বোসাইটোপেনিয়া। নিবিড় পর্যবেক্ষণ / ভর্তির মূল্যায়ন প্রয়োজন।",
 "Platelet count below 100,000/µL: consistent with dengue-associated thrombocytopenia; repeat CBC and monitor.": "প্লাটিলেট ১,০০,০০০/µL-এর নিচে: ডেঙ্গুজনিত থ্রম্বোসাইটোপেনিয়ার সাথে সঙ্গতিপূর্ণ; CBC আবার করুন ও পর্যবেক্ষণে রাখুন।",
 "Leukopenia (WBC < 4,000/µL) is a common early dengue finding.": "লিউকোপেনিয়া (WBC < ৪,০০০/µL) ডেঙ্গুর শুরুর দিকে সাধারণ লক্ষণ।",
 "Vomiting with low platelets: possible warning sign. Assess hydration, abdominal pain, bleeding and haematocrit.": "কম প্লাটিলেটের সাথে বমি: সম্ভাব্য সতর্ক লক্ষণ। পানিশূন্যতা, পেটব্যথা, রক্তক্ষরণ ও হেমাটোক্রিট মূল্যায়ন করুন।",
 "Fever with rash: consider the critical phase (days 3-7) and monitor for plasma leakage.": "জ্বরের সাথে র‍্যাশ: ক্রিটিক্যাল ফেজ (৩-৭ দিন) বিবেচনা করুন এবং প্লাজমা লিকেজের জন্য পর্যবেক্ষণ করুন।",
 "The models disagree on this patient. Treat the estimate as uncertain and rely on clinical judgement and laboratory confirmation.": "এই রোগীর ক্ষেত্রে মডেলগুলো একমত নয়। অনুমানটিকে অনিশ্চিত ধরুন এবং ক্লিনিক্যাল বিচারবুদ্ধি ও ল্যাব নিশ্চিতকরণের ওপর নির্ভর করুন।",
 "Platelet count and WBC point in opposite directions (one looks dengue-like, the other does not). This combination is rare in the training data, so the estimate is less reliable.": "প্লাটিলেট ও WBC বিপরীত দিকে ইঙ্গিত করছে (একটি ডেঙ্গুর মতো, অন্যটি নয়)। প্রশিক্ষণ ডেটায় এই সমন্বয় বিরল, তাই অনুমান কম নির্ভরযোগ্য।",
 "No fever entered. The models are built for patients with acute fever; dengue is unlikely without fever, so interpret the estimate with caution.": "জ্বর দেওয়া হয়নি। মডেলগুলো তীব্র জ্বরের রোগীর জন্য তৈরি; জ্বর ছাড়া ডেঙ্গুর সম্ভাবনা কম, তাই অনুমান সতর্কভাবে বিবেচনা করুন।",
 "Please review manually": "নিজে পর্যালোচনা করুন",
 # ---- misc / flash
 "Registration successful. Please log in.": "নিবন্ধন সফল হয়েছে। অনুগ্রহ করে লগইন করুন।", "Invalid email or password.": "ইমেইল বা পাসওয়ার্ড ভুল।", "Confirmed result saved.": "নিশ্চিত ফলাফল সংরক্ষিত হয়েছে।", "Confirmation removed.": "নিশ্চিতকরণ মুছে ফেলা হয়েছে।",
 "Choose the confirmed result.": "নিশ্চিত ফলাফল বাছাই করুন।", "Select gender.": "লিঙ্গ বাছাই করুন।", "Patient name is required.": "রোগীর নাম আবশ্যক।", "Select a valid district or leave it blank.": "সঠিক জেলা বাছুন বা ফাঁকা রাখুন।",
 "Upload discarded.": "আপলোড বাতিল হয়েছে।", "Choose a CSV or Excel file first.": "আগে একটি CSV বা Excel ফাইল বাছুন।", "Confirmed cases sent to Dataset Manager for review.": "নিশ্চিত কেস রিভিউয়ের জন্য ডেটাসেট ম্যানেজারে পাঠানো হয়েছে।", "No confirmed cases yet.": "এখনো কোনো নিশ্চিত কেস নেই।",
 "Email already registered.": "এই ইমেইল আগেই নিবন্ধিত।", "Passwords do not match.": "পাসওয়ার্ড মেলেনি।", "Password must be at least 8 characters.": "পাসওয়ার্ড কমপক্ষে ৮ অক্ষরের হতে হবে।", "Enter a valid name and email.": "সঠিক নাম ও ইমেইল দিন।",
 "RandomForest": "RandomForest", "LogisticRegression": "LogisticRegression", "XGBoost": "XGBoost", "Ensemble": "Ensemble", "NS1": "NS1", "IgM": "IgM", "PCR": "PCR",
 "Division": "বিভাগ",
}
BN.update(DISTRICTS_BN)
for _en, _bn in {"Dhaka": "ঢাকা", "Chattogram": "চট্টগ্রাম", "Rajshahi": "রাজশাহী", "Khulna": "খুলনা", "Barishal": "বরিশাল", "Sylhet": "সিলেট", "Rangpur": "রংপুর", "Mymensingh": "ময়মনসিংহ"}.items():
    BN[_en] = _bn

_FEATURE = {"Platelet Count": "প্লাটিলেট কাউন্ট", "WBC": "WBC", "Age": "বয়স", "Duration_of_Fever": "জ্বরের দিন"}
_UNIT = lambda s: s.replace(" days", " দিন").replace(" h", " ঘণ্টা").replace(" min", " মিনিট")
_risk = {"Low": "কম", "Moderate": "মাঝারি", "High": "উচ্চ"}
_lab = {"Positive": "পজিটিভ", "Negative": "নেগেটিভ"}
PATTERNS = [
 (r"Showing (\d+)–(\d+) of (\d+) records", lambda m: f"মোট {m[3]}টি রেকর্ডের মধ্যে {m[1]}–{m[2]} দেখানো হচ্ছে"),
 (r"(\d+) predictions? made", lambda m: f"{m[1]}টি প্রেডিকশন করা হয়েছে"),
 (r"(\d+) prediction\(s\) awaiting laboratory confirmation →", lambda m: f"{m[1]}টি প্রেডিকশন ল্যাব নিশ্চিতকরণের অপেক্ষায় →"),
 (r"of (\d+) predictions(?: \((\d+)%\))?", lambda m: f"মোট {m[1]}টি প্রেডিকশনের মধ্যে" + (f" ({m[2]}%)" if m[2] else "")),
 (r"(\d+) days", lambda m: f"{m[1]} দিন"), (r"last (\d+) days", lambda m: f"গত {m[1]} দিন"),
 (r"([\d.]+)% of predictions", lambda m: f"প্রেডিকশনের {m[1]}%"),
 (r"(.+) · PU Dengue Expert System", lambda m: f"{_tr(m[1])} · পিইউ ডেঙ্গু এক্সপার্ট সিস্টেম"),
 (r"Hello, Dr\. (.+?) 👋", lambda m: f"হ্যালো, ডা. {m[1]} 👋"),
 (r"· (\d+) training records · v(\S+)", lambda m: f"· {m[1]}টি প্রশিক্ষণ রেকর্ড · v{m[2]}"),
 (r"(\d+) records", lambda m: f"{m[1]}টি রেকর্ড"),
 (r"Update Learning \(([+-]\d+)\)", lambda m: f"শিক্ষণ হালনাগাদ করুন ({m[1]})"),
 (r"Pending: ([+-]\d+) records not yet learned", lambda m: f"অপেক্ষমাণ: {m[1]}টি রেকর্ড এখনো শেখা হয়নি"),
 (r"Dataset changed since last training \(([+-]\d+) records\) — update learning to use it", lambda m: f"শেষ প্রশিক্ষণের পর ডেটাসেট বদলেছে ({m[1]}টি রেকর্ড) — ব্যবহার করতে শিক্ষণ হালনাগাদ করুন"),
 (r"Add (\d+) records to training dataset", lambda m: f"{m[1]}টি রেকর্ড প্রশিক্ষণ ডেটাসেটে যোগ করুন"),
 (r"Upload review · (.+)", lambda m: f"আপলোড রিভিউ · {m[1]}"), (r"Upload #(\d+) · PU Dengue Expert System", lambda m: f"আপলোড #{m[1]} · পিইউ ডেঙ্গু এক্সপার্ট সিস্টেম"),
 (r"Rows rejected \(showing first (\d+)\)", lambda m: f"বাদ পড়া সারি (প্রথম {m[1]}টি দেখানো হচ্ছে)"),
 (r"(\d+) false alarm\(s\) \(FP\)", lambda m: f"{m[1]}টি ভুল সতর্কতা (FP)"),
 (r"of (\d+) predictions \((\d+)%\)", lambda m: f"মোট {m[1]}টি প্রেডিকশনের ({m[2]}%)"),
 (r"95% CI ([\d.]+)–([\d.]+)%", lambda m: f"৯৫% আস্থা-সীমা {m[1]}–{m[2]}%"),
 (r"Only (\d+) confirmed case\(s\): the figures are unstable, see the wide confidence intervals\. Interpret with caution\.", lambda m: f"মাত্র {m[1]}টি নিশ্চিত কেস: সংখ্যাগুলো অস্থির, আস্থা-সীমা প্রশস্ত। সতর্কভাবে ব্যাখ্যা করুন।"),
 (r"Of (\d+) confirmed case\(s\) flagged “Uncertain”, (\d+) were still predicted correctly\.", lambda m: f"“অনিশ্চিত” চিহ্নিত {m[1]}টি নিশ্চিত কেসের মধ্যে {m[2]}টি সঠিকভাবে প্রেডিক্ট হয়েছে।"),
 (r"(\d+) vs (\d+)", lambda m: f"{m[1]} বনাম {m[2]}"),
 (r"Model estimate: (\w+) risk · (\w+)", lambda m: f"মডেলের অনুমান: {_risk.get(m[1], m[1])} ঝুঁকি · {_lab.get(m[2], m[2])}"),
 (r"(\w+) risk", lambda m: f"{_risk.get(m[1], m[1])} ঝুঁকি"),
 (r"Yes, (\d+) day\(s\)", lambda m: f"হ্যাঁ, {m[1]} দিন"), (r"(\d+) years / (\w+)", lambda m: f"{m[1]} বছর / {BN.get(m[2], m[2])}"), (r"(\d+) years", lambda m: f"{m[1]} বছর"),
 (r"(\w+) · registered (.+) · (\d+) visits?", lambda m: f"{BN.get(m[1], m[1])} · নিবন্ধিত {m[2]} · {m[3]}টি ভিজিট"),
 (r"Model (\w+) · version (\S+) · (.+) \(BST\)", lambda m: f"মডেল {m[1]} · ভার্সন {m[2]} · {m[3]} (বাংলাদেশ সময়)"),
 (r"(\w+) \(version (\S+)\)", lambda m: f"{m[1]} (ভার্সন {m[2]})"), (r"(.+) \(BST\)", lambda m: f"{m[1]} (বাংলাদেশ সময়)"),
 (r"Brier ([\d.]+) · threshold ([\d.]+) · hold-out test", lambda m: f"Brier {m[1]} · থ্রেশহোল্ড {m[2]} · হোল্ড-আউট টেস্ট"),
 (r"([\d.]+)% · (\w+)", lambda m: f"{m[1]}% · {_lab.get(m[2], m[2])}"),
 (r"Platelet count ([\d,]+)/µL is below ([\d,]+)/µL: critical thrombocytopenia\. Urgent clinical assessment advised\.", lambda m: f"প্লাটিলেট কাউন্ট {m[1]}/µL, যা {m[2]}/µL-এর নিচে: গুরুতর থ্রম্বোসাইটোপেনিয়া। জরুরি ক্লিনিক্যাল মূল্যায়ন প্রয়োজন।"),
 (r"Platelet count ([\d,]+)/µL is below ([\d,]+)/µL: monitor closely and repeat CBC\.", lambda m: f"প্লাটিলেট কাউন্ট {m[1]}/µL, যা {m[2]}/µL-এর নিচে: নিবিড় পর্যবেক্ষণ করুন ও CBC আবার করুন।"),
 (r"Rapid platelet fall: -(\d+)% in (.+?) \(([\d,]+) to ([\d,]+)/µL\)\. Possible progression towards the critical phase\.", lambda m: f"দ্রুত প্লাটিলেট পতন: {_UNIT(m[2])} এর মধ্যে -{m[1]}% ({m[3]} থেকে {m[4]}/µL)। ক্রিটিক্যাল ফেজের দিকে অগ্রগতির সম্ভাবনা।"),
 (r"Platelet count is recovering \(\+(\d+)% since the previous visit\)\.", lambda m: f"প্লাটিলেট কাউন্ট বাড়ছে (আগের ভিজিটের তুলনায় +{m[1]}%)।"),
 (r"WBC ([\d,]+)/µL: leukopenia, a common dengue finding\.", lambda m: f"WBC {m[1]}/µL: লিউকোপেনিয়া, ডেঙ্গুর একটি সাধারণ লক্ষণ।"),
 (r"(Platelet Count|WBC|Age|Duration_of_Fever) = ([\d.]+) is outside the training range \(([\d.]+)-([\d.]+)\); the estimate may be less reliable\.", lambda m: f"{_FEATURE[m[1]]} = {m[2]} প্রশিক্ষণ ডেটার সীমার ({m[3]}-{m[4]}) বাইরে; অনুমান কম নির্ভরযোগ্য হতে পারে।"),
 (r"The (\w+) model estimates a ([\d.]+)% probability of dengue infection \((\w+) risk\)\. Key inputs: platelets ([\d,]+)/µL, WBC ([\d,]+)/µL, fever (?:for (\d+) day\(s\)|absent)\.( Confidence is LOW \(models disagree or lab values conflict\): review this case manually\.)?",
  lambda m: f"{m[1]} মডেল ডেঙ্গু সংক্রমণের সম্ভাবনা {m[2]}% অনুমান করছে ({_risk.get(m[3], m[3])} ঝুঁকি)। মূল ইনপুট: প্লাটিলেট {m[4]}/µL, WBC {m[5]}/µL, জ্বর " + (f"{m[6]} দিন।" if m[6] else "নেই।") + (" আস্থা কম (মডেল একমত নয় বা ল্যাব মান পরস্পরবিরোধী): কেসটি নিজে পর্যালোচনা করুন।" if m[7] else "")),
]
PATTERNS = [(re.compile(p, re.S), f) for p, f in PATTERNS]
BN.update({
 "Outcome must be the confirmed diagnosis (NS1 / IgM / PCR result), never the model's prediction. Wrong labels teach the models wrong patterns.": "Outcome হতে হবে নিশ্চিত রোগনির্ণয় (NS1 / IgM / PCR ফলাফল), কখনোই মডেলের প্রেডিকশন নয়। ভুল লেবেল মডেলকে ভুল প্যাটার্ন শেখায়।",
 "Units: Platelet and WBC are per µL (e.g. 85000, not 85).": "একক: Platelet ও WBC প্রতি µL-এ (যেমন 85000, 85 নয়)।",
 "If Fever = No, Duration_of_Fever must be 0; if Fever = Yes, it must be 1 or more.": "Fever = No হলে Duration_of_Fever ০ হতে হবে; Fever = Yes হলে ১ বা তার বেশি।",
 "Column order does not matter and common names work (e.g. Sex, Platelets). Extra columns are ignored. Max 10 MB, .csv or .xlsx.": "কলামের ক্রম গুরুত্বপূর্ণ নয় এবং প্রচলিত নাম চলে (যেমন Sex, Platelets)। বাড়তি কলাম উপেক্ষা করা হয়। সর্বোচ্চ ১০ MB, .csv বা .xlsx।",
 "If sensitivity here is much lower than on the dashboard, this data differs from the training population — valuable to learn from, but review it carefully.": "এখানে Sensitivity ড্যাশবোর্ডের চেয়ে অনেক কম হলে বুঝতে হবে এই ডেটা প্রশিক্ষণের জনগোষ্ঠী থেকে আলাদা — এ থেকে শেখা মূল্যবান, তবে সাবধানে পর্যালোচনা করুন।",
 "Needs at least 10 new valid records to evaluate.": "মূল্যায়নের জন্য অন্তত ১০টি নতুন বৈধ রেকর্ড দরকার।",
 "History": "ইতিহাস", "Login": "লগইন", "Register": "নিবন্ধন", "Not found": "পাওয়া যায়নি", "Remove": "সরান", "Required columns:": "আবশ্যক কলাম:",
})
PATTERNS += [(re.compile(p, re.S), f) for p, f in [
 (r"How the current models perform on the (\d+) new records they have never seen \(true external validation\)\.", lambda m: f"বর্তমান মডেলগুলো আগে না-দেখা {m[1]}টি নতুন রেকর্ডে কেমন করে (প্রকৃত বহিঃযাচাই)।"),
 (r"Report (\S+)", lambda m: f"রিপোর্ট {m[1]}"),
]]
_MONTHS = {"Jan": "জানু", "Feb": "ফেব্রু", "Mar": "মার্চ", "Apr": "এপ্রিল", "May": "মে", "Jun": "জুন", "Jul": "জুলাই", "Aug": "আগস্ট", "Sep": "সেপ্টে", "Oct": "অক্টো", "Nov": "নভে", "Dec": "ডিসে"}
_MON = re.compile(r"\b(\d{1,2}) (" + "|".join(_MONTHS) + r")\b")

PHRASES = [("Active model:", "সক্রিয় মডেল:"), (" training records", "টি প্রশিক্ষণ রেকর্ড")]

_TEXT = re.compile(r">([^<>]+)<")
_ATTR = re.compile(r'\b(placeholder|title|aria-label)="([^"]*)"')
_OPT = re.compile(r"<option(?![^>]*\bvalue=)([^>]*)>([^<]*)</option>")
_SCRIPT = re.compile(r"(<script.*?</script>|<style.*?</style>)", re.S)


def _tr(s):
    s = " ".join(s.split())
    if s in BN: return BN[s]
    for rx, f in PATTERNS:
        m = rx.fullmatch(s)
        if m:
            try: return f(m)
            except Exception: break
    return s


def _text(m):
    raw = m.group(1)
    core = html.unescape(raw).strip()
    if not core: return m.group(0)
    out = _tr(core)
    if out == core:
        for k, v in PHRASES:
            if k in core: out = out.replace(k, v)
    out = _MON.sub(lambda x: f"{x[1]} {_MONTHS[x[2]]}", out)
    if out == core: return m.group(0)
    lead = raw[:len(raw) - len(raw.lstrip())]; trail = raw[len(raw.rstrip()):]
    return ">" + lead + html.escape(out, quote=False) + trail + "<"


def _attr(m):
    v = html.unescape(m.group(2)); out = _tr(v)
    return m.group(0) if out == v else f'{m.group(1)}="{html.escape(out, quote=True)}"'


def translate_html(body):
    body = _OPT.sub(lambda m: f'<option value="{m.group(2).strip()}"{m.group(1)}>{m.group(2)}</option>', body)   # keep submitted values English
    parts = _SCRIPT.split(body)
    for i in range(0, len(parts), 2):
        parts[i] = _ATTR.sub(_attr, _TEXT.sub(_text, parts[i]))
    return "".join(parts)


def translate_response(resp, lang):
    if lang != "bn" or resp.mimetype != "text/html" or resp.direct_passthrough: return resp
    resp.set_data(translate_html(resp.get_data(as_text=True)))
    return resp
