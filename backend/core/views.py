import re
from datetime import datetime
from django.shortcuts import render, redirect
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.models import User
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt

from core.db_connection import get_collection, is_mongodb_connected
from core.ml_model import predict_crops, get_crop_details


# 1. Home / Landing Page
def home(request):
    return render(request, 'home.html')


# 2. User Registration
def signup_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        email = request.POST.get('email', '').strip()
        password = request.POST.get('password', '')
        confirm_password = request.POST.get('confirm_password', '')

        # Simple validations
        if not username or not email or not password:
            messages.error(request, 'Please fill in all required fields.')
            return render(request, 'signup.html')

        if password != confirm_password:
            messages.error(request, 'Passwords do not match.')
            return render(request, 'signup.html')

        # Password strength checks
        if len(password) < 8 or len(password) > 20:
            messages.error(request, 'Password must be 8–20 characters long.')
            return render(request, 'signup.html')
        if not any(c.isupper() for c in password):
            messages.error(request, 'Password must contain at least one uppercase letter.')
            return render(request, 'signup.html')
        if not any(c.isdigit() for c in password):
            messages.error(request, 'Password must contain at least one number.')
            return render(request, 'signup.html')

        if User.objects.filter(username=username).exists():
            messages.error(request, 'Username already taken. Please choose another.')
            return render(request, 'signup.html')

        if User.objects.filter(email=email).exists():
            messages.error(request, 'Email already registered. Please login instead.')
            return render(request, 'signup.html')

        try:
            # Create user in SQLite
            user = User.objects.create_user(username=username, email=email, password=password)
            user.save()

            # Sync user profile to MongoDB
            user_collection = get_collection('users')
            user_collection.insert_one({
                'username': username,
                'email': email,
                'created_at': datetime.now().isoformat(),
                'location': request.POST.get('location', ''),
                'farm_size': request.POST.get('farm_size', '')
            })

            messages.success(request, 'Account created successfully! Please login.')
            return redirect('login')
        except Exception as e:
            messages.error(request, f'Error creating account: {str(e)}')
            return render(request, 'signup.html')

    return render(request, 'signup.html')


# 3. User Login
def login_view(request):
    if request.user.is_authenticated:
        return redirect('dashboard')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        if not username or not password:
            messages.error(request, 'Please enter both username and password.')
            return render(request, 'login.html')

        user = authenticate(request, username=username, password=password)

        if user is not None:
            login(request, user)
            messages.success(request, f'Welcome back, {user.username}!')
            return redirect('dashboard')
        else:
            messages.error(request, 'Invalid username or password.')

    return render(request, 'login.html')


# 4. User Logout
def logout_view(request):
    logout(request)
    messages.info(request, 'You have been logged out successfully.')
    return redirect('home')


# Regional weather & seasonal farming data
REGION_WEATHER = {
    'Punjab': {
        'region_label': 'Punjab',
        'temp': '22\u00b0C',
        'humidity': '50%',
        'rainfall': '65 mm',
        'condition': 'Clear & Dry',
        'icon': 'fa-sun',
        'icon_color': 'text-warning',
        'season': 'Rabi Season',
        'tip_title': 'Rabi Crop Preparation',
        'tip_body': "Punjab's cool winters are ideal for Wheat and Mustard. Ensure adequate pre-sowing irrigation. Watch for yellow rust in dense wheat stands — spray triazole fungicides preventively in November."
    },
    'Gujarat': {
        'region_label': 'Gujarat',
        'temp': '30\u00b0C',
        'humidity': '55%',
        'rainfall': '75 mm',
        'condition': 'Hot & Semi-Arid',
        'icon': 'fa-temperature-high',
        'icon_color': 'text-danger',
        'season': 'Kharif Season',
        'tip_title': 'Managing Cotton in Black Soil',
        'tip_body': "Botad's deep black regur soil retains moisture well. Avoid overwatering Cotton — waterlogging triggers root rot. Monitor for Pink Bollworm after boll formation, and apply pheromone traps early."
    },
    'Karnataka / South': {
        'region_label': 'Karnataka / South',
        'temp': '27\u00b0C',
        'humidity': '78%',
        'rainfall': '150 mm',
        'condition': 'Warm & Humid',
        'icon': 'fa-cloud-showers-heavy',
        'icon_color': 'text-info',
        'season': 'Southwest Monsoon',
        'tip_title': 'Monsoon Crop Protection',
        'tip_body': "Karnataka's high humidity during southwest monsoon creates ideal conditions for fungal diseases. Apply preventive copper-based sprays on Banana and Coffee. Ensure drainage furrows are clear to prevent root rot."
    },
    'West Bengal / East': {
        'region_label': 'West Bengal / East',
        'temp': '28\u00b0C',
        'humidity': '85%',
        'rainfall': '220 mm',
        'condition': 'Humid & Rainy',
        'icon': 'fa-cloud-rain',
        'icon_color': 'text-primary',
        'season': 'Kharif',
        'tip_title': 'Aman Rice Disease Alert',
        'tip_body': 'High humidity in Bengal favours Rice Blast and Bacterial Leaf Blight during Aman season. Maintain a 5 cm water depth in paddy fields. Avoid excess nitrogen — it increases blast susceptibility significantly.'
    },
}

DEFAULT_WEATHER = {
    'region_label': 'India',
    'temp': '27\u00b0C',
    'humidity': '64%',
    'rainfall': '110 mm',
    'condition': 'Seasonal',
    'icon': 'fa-cloud-sun',
    'icon_color': 'text-warning',
    'season': 'Growing Season',
    'tip_title': 'Managing High Soil Nitrogen',
    'tip_body': 'High Nitrogen levels can lead to rapid vegetative growth but leaves plants vulnerable to fungal blights. If your N reading is above 120, consider wider plant spacing to reduce canopy humidity and improve drainage.'
}


# Maps every Indian state/UT to the crop recommender region key
STATE_TO_REGION = {
    # Punjab region
    'Punjab': 'Punjab', 'Haryana': 'Punjab', 'Himachal Pradesh': 'Punjab',
    'Jammu and Kashmir': 'Punjab', 'Ladakh': 'Punjab', 'Chandigarh': 'Punjab',
    'Delhi': 'Punjab', 'Uttar Pradesh': 'Punjab', 'Uttarakhand': 'Punjab',
    # Gujarat region
    'Gujarat': 'Gujarat', 'Rajasthan': 'Gujarat', 'Maharashtra': 'Gujarat',
    'Madhya Pradesh': 'Gujarat', 'Goa': 'Gujarat',
    'Dadra and Nagar Haveli and Daman and Diu': 'Gujarat',
    # Karnataka / South region
    'Karnataka': 'Karnataka / South', 'Kerala': 'Karnataka / South',
    'Tamil Nadu': 'Karnataka / South', 'Andhra Pradesh': 'Karnataka / South',
    'Telangana': 'Karnataka / South', 'Lakshadweep': 'Karnataka / South',
    'Puducherry': 'Karnataka / South',
    # West Bengal / East region
    'West Bengal': 'West Bengal / East', 'Bihar': 'West Bengal / East',
    'Jharkhand': 'West Bengal / East', 'Odisha': 'West Bengal / East',
    'Chhattisgarh': 'West Bengal / East', 'Assam': 'West Bengal / East',
    'Meghalaya': 'West Bengal / East', 'Tripura': 'West Bengal / East',
    'Manipur': 'West Bengal / East', 'Mizoram': 'West Bengal / East',
    'Nagaland': 'West Bengal / East', 'Arunachal Pradesh': 'West Bengal / East',
    'Sikkim': 'West Bengal / East', 'Andaman and Nicobar Islands': 'West Bengal / East',
}


# 5. User Dashboard
@login_required
def dashboard(request):
    diag_col = get_collection('diagnostics')
    user_diags = list(diag_col.find({'username': request.user.username}))

    user_diags.sort(key=lambda x: x.get('date', ''), reverse=True)

    total_scans = len(user_diags)
    recent_scans = user_diags[:3]

    weather = DEFAULT_WEATHER
    user_location = ''
    try:
        user_col = get_collection('users')
        profile = user_col.find_one({'username': request.user.username})
        if profile and profile.get('location'):
            user_location = profile['location'].strip()
            region_key = STATE_TO_REGION.get(user_location, '')
            base_weather = REGION_WEATHER.get(region_key, DEFAULT_WEATHER)
            # Show user's actual state name in the widget, not the broad zone
            weather = dict(base_weather)
            weather['region_label'] = user_location
    except Exception:
        pass

    context = {
        'total_scans': total_scans,
        'recent_scans': recent_scans,
        'db_connection': 'MongoDB' if is_mongodb_connected() else 'JSON Database',
        'weather': weather,
        'user_location': user_location,
    }
    return render(request, 'dashboard.html', context)


# 6. Crop Recommendation View
@login_required
def crop_recommender(request):
    results = None
    inputs = None

    user_region = ''
    user_location = ''
    try:
        user_col = get_collection('users')
        profile = user_col.find_one({'username': request.user.username})
        if profile and profile.get('location'):
            user_location = profile['location'].strip()
            user_region = user_location  # ml_model handles zone resolution from state name
    except Exception:
        pass

    if request.method == 'POST':
        try:
            n = float(request.POST.get('nitrogen', 0))
            p = float(request.POST.get('phosphorus', 0))
            k = float(request.POST.get('potassium', 0))
            ph = float(request.POST.get('ph', 7.0))
            temp = float(request.POST.get('temperature', 25.0))
            humidity = float(request.POST.get('humidity', 60.0))
            rainfall = float(request.POST.get('rainfall', 100.0))
            region_input = request.POST.get('region', '').strip()
            region = STATE_TO_REGION.get(region_input, region_input)

            inputs = {
                'n': n, 'p': p, 'k': k, 'ph': ph,
                'temp': temp, 'humidity': humidity, 'rainfall': rainfall,
                'region': region_input
            }

            results = predict_crops(n, p, k, ph, temp, humidity, rainfall, region_input)

            rec_col = get_collection('recommendations')
            rec_col.insert_one({
                'username': request.user.username,
                'date': datetime.now().isoformat(),
                'inputs': inputs,
                'recommendations': [{'crop': r['crop'], 'score': r['score']} for r in results]
            })

        except ValueError:
            messages.error(request, 'Please enter valid numeric values for all soil parameters.')

    return render(request, 'crop_recommender.html', {
        'results': results,
        'inputs': inputs,
        'user_region': user_region,
        'user_location': user_location,
    })


# 7. Crop Disease Identifier View
@login_required
def disease_identifier(request):
    if request.method == 'POST':
        crop = request.POST.get('crop', '').strip()
        selected_symptoms = request.POST.getlist('symptoms')

        if not crop or not selected_symptoms:
            return JsonResponse({'status': 'error', 'message': 'Please select a crop and at least one symptom.'}, status=400)

        disease_col = get_collection('diseases')
        # Match crop in diseases database
        import re
        crop_diseases = list(disease_col.find({'crop': {'$regex': f'^{re.escape(crop)}$', '$options': 'i'}}))
        if not crop_diseases:
            crop_diseases = list(disease_col.find({'crop': {'$regex': re.escape(crop), '$options': 'i'}}))

        matches = []
        for d in crop_diseases:
            disease_symptoms = [s.lower().strip() for s in d.get('symptoms', [])]
            match_count = 0

            for sym in selected_symptoms:
                sym_clean = sym.lower().strip()
                matched = False
                for ds in disease_symptoms:
                    if sym_clean in ds or ds in sym_clean:
                        matched = True
                        break
                    sym_words = set(w for w in sym_clean.split() if len(w) > 3)
                    ds_words = set(w for w in ds.split() if len(w) > 3)
                    if sym_words and ds_words and (sym_words & ds_words):
                        matched = True
                        break
                if matched:
                    match_count += 1

            total_possible = len(selected_symptoms)
            score = (match_count / total_possible) * 100 if total_possible > 0 else 0

            if score > 0:
                raw_disease = d.get('disease') or d.get('name', 'Crop Disease')
                sci_name = d.get('scientific_name', 'N/A')
                disease_title = raw_disease

                if '(' in raw_disease and ')' in raw_disease:
                    parts = raw_disease.split('(')
                    disease_title = parts[0].strip()
                    if sci_name == 'N/A':
                        sci_name = parts[1].replace(')', '').strip()

                cause_text = d.get('cause') or d.get('description', 'Fungal/bacterial pathogen affecting leaves and stems.')

                prev_raw = d.get('prevention', [])
                if isinstance(prev_raw, str):
                    org_list = [p.strip() for p in prev_raw.split(';') if p.strip()]
                elif isinstance(prev_raw, list):
                    org_list = prev_raw
                else:
                    org_list = ['Maintain field sanitation', 'Use certified disease-free seeds']

                treat_raw = d.get('treatment') or d.get('chemical_control', [])
                if isinstance(treat_raw, str):
                    chem_list = [t.strip() for t in treat_raw.split(';') if t.strip()]
                elif isinstance(treat_raw, list):
                    chem_list = treat_raw
                else:
                    chem_list = ['Apply recommended fungicide or bactericide upon initial symptom appearance.']

                matches.append({
                    'disease': disease_title,
                    'scientific_name': sci_name,
                    'description': cause_text,
                    'organic_control': org_list if org_list else ['Practice crop rotation and organic neem oil spray.'],
                    'chemical_control': chem_list if chem_list else ['Apply targeted copper or systemic fungicide.'],
                    'prevention': org_list if org_list else ['Observe crops regularly and ensure field sanitation.'],
                    'score': round(score, 1)
                })

        matches.sort(key=lambda x: x['score'], reverse=True)

        if matches:
            if matches[0]['score'] >= 40.0:
                matches[0]['score'] = round(min(100.0, matches[0]['score'] * 1.25), 1)
                if matches[0]['score'] > 85.0:
                    matches[0]['score'] = 100.0
            result = matches[0]
        else:
            result = {
                'disease': 'Healthy / Undetermined',
                'scientific_name': 'N/A',
                'description': 'No significant matching disease found. Crop appears healthy or may have minor nutrient deficiencies.',
                'organic_control': ['Maintain proper watering.', 'Apply balanced organic fertilizers.'],
                'chemical_control': ['No chemical action needed unless symptoms worsen.'],
                'prevention': ['Observe crop regularly.', 'Ensure good soil hygiene.'],
                'score': 100.0
            }

        diag_col = get_collection('diagnostics')
        diag_col.insert_one({
            'username': request.user.username,
            'date': datetime.now().isoformat(),
            'crop': crop,
            'selected_symptoms': selected_symptoms,
            'result_disease': result['disease'],
            'scientific_name': result['scientific_name'],
            'score': result['score']
        })

        return JsonResponse({'status': 'success', 'result': result, 'all_matches': matches})

    return render(request, 'disease_identifier.html')


# 8. User Diagnostic History
@login_required
def disease_history(request):
    diag_col = get_collection('diagnostics')
    history = list(diag_col.find({'username': request.user.username}))
    for item in history:
        try:
            dt = datetime.fromisoformat(item.get('date', ''))
            item['formatted_date'] = dt.strftime('%d %b %Y, %I:%M %p')
        except Exception:
            item['formatted_date'] = item.get('date', 'N/A')
    history.sort(key=lambda x: x.get('date', ''), reverse=True)
    return render(request, 'disease_history.html', {'history': history})


# 9. Smart Chatbot Helper
@csrf_exempt
@login_required
def chatbot_view(request):
    if request.method == 'POST':
        query = request.POST.get('message', request.POST.get('query', '')).strip()
        if not query:
            return JsonResponse({'status': 'error', 'reply': 'Please ask a valid agricultural question.'}, status=400)

        q_clean = query.lower()
        disease_col = get_collection('diseases')
        all_diseases = list(disease_col.find({}))

        matched_disease = None
        for d in all_diseases:
            dis_name = (d.get('disease') or d.get('name', '')).lower()
            if dis_name and dis_name in q_clean:
                matched_disease = d
                break
            for word in dis_name.split():
                if len(word) > 4 and word in q_clean:
                    matched_disease = d
                    break
            if matched_disease:
                break

        crops_list = [
            'rice', 'maize', 'wheat', 'barley', 'pearl millet', 'sorghum', 'finger millet', 'ragi',
            'oats', 'chickpea', 'pigeon pea', 'lentil', 'green gram', 'black gram', 'kidney beans',
            'cotton', 'sugarcane', 'jute', 'tobacco', 'rubber', 'groundnuts', 'mustard', 'soybeans',
            'sunflower', 'sesame', 'castor', 'safflower', 'coffee', 'tea', 'coconut', 'cashew',
            'mango', 'banana', 'orange', 'apple', 'grapes', 'pomegranate', 'papaya', 'watermelon',
            'guava', 'pineapple', 'jackfruit', 'litchi', 'lemon', 'potato', 'tomato', 'onion',
            'cauliflower', 'cabbage', 'brinjal', 'lady finger', 'chilli', 'pumpkin', 'black pepper',
            'cardamom', 'ginger', 'turmeric', 'garlic', 'coriander', 'cumin', 'fenugreek'
        ]
        matched_crop = None
        for c in crops_list:
            if c in q_clean:
                matched_crop = c
                break

        is_grow = any(k in q_clean for k in ['grow', 'cultivate', 'plant', 'farming', 'effectively', 'produce', 'yield', 'how to', 'technique', 'guide'])
        is_disease = any(k in q_clean for k in ['disease', 'cure', 'treatment', 'blight', 'rot', 'wilt', 'rust', 'spot', 'virus', 'infection', 'remedy'])
        is_fertilizer = any(k in q_clean for k in ['fertilizer', 'npk', 'nitrogen', 'phosphorus', 'potassium', 'urea', 'dap', 'manure', 'soil', 'nutrient'])
        is_water = any(k in q_clean for k in ['water', 'irrigation', 'drip', 'rain', 'drought', 'moisture'])
        is_pest = any(k in q_clean for k in ['pest', 'insect', 'bug', 'worm', 'fly', 'borer', 'caterpillar', 'spray', 'neem'])
        is_scheme = any(k in q_clean for k in ['scheme', 'subsidy', 'loan', 'pm kisan', 'insurance', 'government', 'policy'])
        is_mandi = any(k in q_clean for k in ['price', 'mandi', 'rate', 'msp', 'market', 'sell', 'cost'])

        if matched_crop and is_grow:
            crop_name = 'Finger Millet (Ragi)' if matched_crop == 'ragi' else matched_crop.capitalize()
            details = get_crop_details(matched_crop.title())
            reply = (
                f"ICON_SEEDLING **Effective Cultivation Guide for {crop_name}**\n\n"
                f"**1. Soil & Climate:** {details.get('soil', 'Well-drained fertile loamy soil.')}\n"
                f"Growth Duration: **{details.get('duration', '90-120 days')}**\n\n"
                f"**2. Land Prep:** Plow 2-3 times for fine tilth. Ensure good drainage.\n\n"
                f"**3. Irrigation:** Maintain moisture during flowering. Use drip/sprinkler irrigation.\n\n"
                f"**4. Fertilizer:** Apply balanced NPK. Use our **Crop Recommender** for exact targets!\n\n"
                f"**5. Key Tip:** {details.get('tips', 'Rotate crops and monitor foliage for early disease signs.')}"
            ).replace('ICON_SEEDLING', 'SUCCESS')
        elif matched_disease:
            dis_title = matched_disease.get('disease') or matched_disease.get('name', 'Crop Disease')
            reply = (
                f"ICON_BUG **Disease:** {dis_title}\n\n"
                f"**Cause:** {matched_disease.get('cause') or matched_disease.get('description', 'Pathogen-induced crop disease.')}\n\n"
                f"ICON_LEAF **Prevention:** {matched_disease.get('prevention', 'Maintain field sanitation and crop rotation.')}\n\n"
                f"ICON_FLASK **Treatment:** {matched_disease.get('treatment', 'Apply targeted fungicide or bactericide upon symptom detection.')}"
            ).replace('ICON_BUG', 'DISEASE').replace('ICON_LEAF', '').replace('ICON_FLASK', '')
        elif matched_crop and is_disease:
            crop_dis = [d.get('disease') or d.get('name', '') for d in all_diseases if d.get('crop', '').lower() == matched_crop]
            dis_str = '\n• ' + '\n• '.join(crop_dis[:5]) if crop_dis else 'No severe outbreaks reported.'
            reply = f"**Common Diseases Affecting {matched_crop.capitalize()}:**\n{dis_str}\n\nUse the **Disease Identifier** tool for an instant AI diagnostic scan!"
        elif matched_crop:
            details = get_crop_details(matched_crop.capitalize())
            reply = (
                f"**Agricultural Profile: {matched_crop.capitalize()}**\n\n"
                f"Soil: {details.get('soil', 'N/A')}\n"
                f"Duration: {details.get('duration', 'N/A')}\n"
                f"Tip: {details.get('tips', 'N/A')}\n\n"
                f"Ask me how to grow {matched_crop} effectively or about specific disease treatments!"
            )
        elif is_fertilizer:
            reply = "**Fertilizer Management**\n\nNitrogen (N): Promotes leaf growth\nPhosphorus (P): Root establishment & flowering\nPotassium (K): Disease resistance & grain weight\n\nUse our **Fertilizer Calculator** sidebar tool for precise bag quantities!"
        elif is_water:
            reply = "**Smart Irrigation**\n\nAvoid waterlogging during vegetative stages.\nUse Drip/Sprinkler irrigation to save 40% water.\nCritical watering during flowering and grain filling."
        elif is_pest:
            reply = "**Integrated Pest Management (IPM)**\n\n1. Neem oil sprays + yellow sticky traps for biological control.\n2. Deep summer plowing to expose pest pupae.\n3. Targeted systemic insecticides only when ETL is crossed."
        elif is_scheme:
            reply = "**Government Agricultural Schemes**\n\nPM-KISAN: Rs.6,000/year income support\nPMFBY: Crop insurance for natural calamities\nKCC: Subsidized credit at 4% interest\n\nCheck our **Govt Schemes** page on the sidebar!"
        elif is_mandi:
            reply = "**Mandi Prices & Market Info**\n\nMonitor MSP and APMC Mandi rates to time harvest sales.\nDry grains to <12% moisture before selling.\n\nCheck our **Mandi Rates** page for live prices!"
        elif any(k in q_clean for k in ['hello', 'hi', 'namaste', 'hey', 'help']):
            reply = (
                f"Hello {request.user.username}! I am your **Agrisense AI Agricultural Assistant**. \n\n"
                "I can help with:\n"
                "Crop cultivation (e.g. how to grow rice effectively)\n"
                "Disease identification & treatment\n"
                "NPK fertilizer calculations\n"
                "Government schemes & mandi prices\n\n"
                "How can I assist your farming today?"
            )
        else:
            reply = (
                f"**Agrisense Advisory for:** {query}\n\n"
                "1. Test Soil: Check NPK and pH parameters.\n"
                "2. Sowing: Use certified seeds for your agro-climatic region.\n"
                "3. Management: Balance organic manures with split fertilizer doses.\n\n"
                "Specify a crop (e.g. Rice, Tomato) or ask about diseases or fertilizers!"
            )

        try:
            chat_col = get_collection('chatbot_logs')
            chat_col.insert_one({'username': request.user.username, 'date': datetime.now().isoformat(), 'query': query, 'response': reply})
        except Exception:
            pass

        return JsonResponse({'status': 'success', 'reply': reply})

    return render(request, 'chatbot.html')


# 10. Fertilizer Calculator View
@login_required
def fertilizer_calculator(request):
    results = None
    inputs = None
    if request.method == 'POST':
        try:
            crop = request.POST.get('crop', 'Rice')
            land_size = float(request.POST.get('land_size', 1))
            land_unit = request.POST.get('land_unit', 'Hectares')
            ha_factor = 0.404686 if land_unit == 'Acres' else 1.0
            hectares = land_size * ha_factor
            npk_standards = {
                'Rice': (120, 60, 60), 'Wheat': (120, 60, 40), 'Maize': (120, 60, 40),
                'Cotton': (150, 60, 60), 'Sugarcane': (250, 100, 100),
                'Mustard': (80, 40, 40), 'Potato': (180, 100, 100),
                'Tomato': (150, 100, 150), 'Chickpea': (40, 60, 40), 'Groundnuts': (25, 50, 50),
            }
            base_n, base_p, base_k = npk_standards.get(crop, (100, 60, 40))
            req_n = round(base_n * hectares, 1)
            req_p = round(base_p * hectares, 1)
            req_k = round(base_k * hectares, 1)
            dap_kg = req_p / 0.46
            dap_bags = round(dap_kg / 50, 1)
            remaining_n = max(0, req_n - dap_kg * 0.18)
            urea_kg = remaining_n / 0.46
            urea_bags = round(urea_kg / 50, 1)
            mop_kg = req_k / 0.60
            mop_bags = round(mop_kg / 50, 1)
            results = {
                'req_n': req_n, 'req_p': req_p, 'req_k': req_k,
                'dap_kg': round(dap_kg, 1), 'dap_bags': dap_bags,
                'urea_kg': round(urea_kg, 1), 'urea_bags': urea_bags,
                'mop_kg': round(mop_kg, 1), 'mop_bags': mop_bags,
                'hectares': round(hectares, 2),
                'schedule': [
                    {'stage': 'At Basal Sowing', 'dap': f'{dap_bags} bags DAP', 'mop': f'{mop_bags} bags MOP', 'urea': f'{round(urea_bags * 0.33, 1)} bags Urea'},
                    {'stage': 'First Top Dressing', 'dap': '-', 'mop': '-', 'urea': f'{round(urea_bags * 0.33, 1)} bags Urea'},
                    {'stage': 'Second Top Dressing', 'dap': '-', 'mop': '-', 'urea': f'{round(urea_bags * 0.34, 1)} bags Urea'},
                ]
            }
            inputs = {'crop': crop, 'land_size': land_size, 'land_unit': land_unit}
        except Exception:
            pass
    return render(request, 'fertilizer_calculator.html', {'results': results, 'inputs': inputs})


# 11. PM-KISAN & Govt Agri Schemes Portal
@login_required
def govt_schemes(request):
    schemes = [
        {'title': 'PM-KISAN Samman Nidhi', 'category': 'Financial Support', 'benefit': 'Rs.6,000 per year in 3 equal installments.', 'eligibility': 'All small and marginal landholder farmer families.', 'documents': 'Aadhaar Card, Land Ownership Papers, Active Bank Account.', 'link': 'https://pmkisan.gov.in', 'icon': 'fa-hand-holding-dollar', 'color': 'text-success'},
        {'title': 'PM Fasal Bima Yojana', 'category': 'Crop Insurance', 'benefit': 'Comprehensive insurance cover against crop loss due to droughts, floods, or pests.', 'eligibility': 'All farmers growing notified crops in notified areas.', 'documents': 'Sowing Certificate, Land Records, Bank Passbook.', 'link': 'https://pmfby.gov.in', 'icon': 'fa-shield-halved', 'color': 'text-primary'},
        {'title': 'Kisan Credit Card Scheme', 'category': 'Subsidized Loan', 'benefit': 'Subsidized short-term agricultural credit up to Rs.3 Lakh at effectively 4% interest.', 'eligibility': 'Individual farmers, joint borrowers, tenant farmers, self-help groups.', 'documents': 'Application Form, Land Documents, ID & Address Proof.', 'link': 'https://sbi.co.in/web/agri-rural/agriculture-banking/kisan-credit-card', 'icon': 'fa-credit-card', 'color': 'text-warning'},
        {'title': 'Soil Health Card Scheme', 'category': 'Soil Testing', 'benefit': 'Free soil testing report providing customized NPK and micronutrient recommendations.', 'eligibility': 'All agricultural landholders in India.', 'documents': 'Khasra Number / Land Location details.', 'link': 'https://soilhealth.dac.gov.in', 'icon': 'fa-flask-vial', 'color': 'text-info'},
        {'title': 'PM Krishi Sinchayee Yojana', 'category': 'Irrigation Subsidy', 'benefit': 'Up to 55%-80% financial subsidy on Micro-Irrigation systems.', 'eligibility': 'Farmers owning agricultural land with assured water source.', 'documents': 'Land Title Deed, Aadhaar Card, Water Source proof.', 'link': 'https://pmksy.gov.in', 'icon': 'fa-droplet', 'color': 'text-danger'},
        {'title': 'National Agriculture Market (eNAM)', 'category': 'Market Access', 'benefit': 'Pan-India electronic trading portal enabling farmers to get better prices online.', 'eligibility': 'All registered farmers across mandis linked to eNAM platform.', 'documents': 'Mandi Registration, Bank Account, Aadhaar.', 'link': 'https://enam.gov.in', 'icon': 'fa-store', 'color': 'text-secondary'},
    ]
    return render(request, 'govt_schemes.html', {'schemes': schemes})


# 12. APMC Live Mandi Rates & MSP Tracker
@login_required
def mandi_rates(request):
    msp_data = [
        # Cereals
        {'crop': 'Rice',          'category': 'Cereals',    'msp': '\u20b92,300 / Quintal',   'trend': '+5.2%',  'status': 'up',   'mandi_range': '\u20b92,150 - \u20b92,450',  'icon': 'fa-wheat-awn'},
        {'crop': 'Wheat',         'category': 'Cereals',    'msp': '\u20b92,275 / Quintal',   'trend': '+7.0%',  'status': 'up',   'mandi_range': '\u20b92,250 - \u20b92,500',  'icon': 'fa-wheat-awn'},
        {'crop': 'Maize',         'category': 'Cereals',    'msp': '\u20b92,225 / Quintal',   'trend': '+4.1%',  'status': 'up',   'mandi_range': '\u20b92,100 - \u20b92,350',  'icon': 'fa-wheat-awn'},
        {'crop': 'Barley',        'category': 'Cereals',    'msp': '\u20b91,735 / Quintal',   'trend': '+3.6%',  'status': 'up',   'mandi_range': '\u20b91,700 - \u20b91,900',  'icon': 'fa-wheat-awn'},
        {'crop': 'Pearl Millet',  'category': 'Cereals',    'msp': '\u20b92,625 / Quintal',   'trend': '+5.8%',  'status': 'up',   'mandi_range': '\u20b92,500 - \u20b92,800',  'icon': 'fa-wheat-awn'},
        {'crop': 'Sorghum',       'category': 'Cereals',    'msp': '\u20b93,371 / Quintal',   'trend': '+2.9%',  'status': 'up',   'mandi_range': '\u20b93,200 - \u20b93,600',  'icon': 'fa-wheat-awn'},
        {'crop': 'Finger Millet', 'category': 'Cereals',    'msp': '\u20b94,290 / Quintal',   'trend': '+6.4%',  'status': 'up',   'mandi_range': '\u20b94,100 - \u20b94,500',  'icon': 'fa-wheat-awn'},
        {'crop': 'Oats',          'category': 'Cereals',    'msp': '\u20b92,000 / Quintal',   'trend': '+2.1%',  'status': 'up',   'mandi_range': '\u20b91,800 - \u20b92,200',  'icon': 'fa-wheat-awn'},
        # Pulses
        {'crop': 'Chickpea',      'category': 'Pulses',     'msp': '\u20b95,440 / Quintal',   'trend': '+3.5%',  'status': 'up',   'mandi_range': '\u20b95,200 - \u20b95,700',  'icon': 'fa-circle-dot'},
        {'crop': 'Pigeon Pea',    'category': 'Pulses',     'msp': '\u20b97,550 / Quintal',   'trend': '+4.8%',  'status': 'up',   'mandi_range': '\u20b97,200 - \u20b98,000',  'icon': 'fa-circle-dot'},
        {'crop': 'Lentil',        'category': 'Pulses',     'msp': '\u20b96,425 / Quintal',   'trend': '+5.1%',  'status': 'up',   'mandi_range': '\u20b96,200 - \u20b96,700',  'icon': 'fa-circle-dot'},
        {'crop': 'Green Gram',    'category': 'Pulses',     'msp': '\u20b98,682 / Quintal',   'trend': '+7.2%',  'status': 'up',   'mandi_range': '\u20b98,400 - \u20b99,000',  'icon': 'fa-circle-dot'},
        {'crop': 'Black Gram',    'category': 'Pulses',     'msp': '\u20b97,400 / Quintal',   'trend': '-0.8%',  'status': 'down', 'mandi_range': '\u20b97,100 - \u20b97,800',  'icon': 'fa-circle-dot'},
        {'crop': 'Kidney Beans',  'category': 'Pulses',     'msp': '\u20b96,600 / Quintal',   'trend': '+3.2%',  'status': 'up',   'mandi_range': '\u20b96,200 - \u20b97,000',  'icon': 'fa-circle-dot'},
        # Cash Crops
        {'crop': 'Cotton',        'category': 'Cash Crops', 'msp': '\u20b97,121 / Quintal',   'trend': '+8.5%',  'status': 'up',   'mandi_range': '\u20b96,800 - \u20b97,450',  'icon': 'fa-cloud'},
        {'crop': 'Sugarcane',     'category': 'Cash Crops', 'msp': '\u20b9315 / Quintal',     'trend': '+3.2%',  'status': 'up',   'mandi_range': '\u20b9310 - \u20b9340',       'icon': 'fa-chart-line'},
        {'crop': 'Jute',          'category': 'Cash Crops', 'msp': '\u20b95,050 / Quintal',   'trend': '+2.4%',  'status': 'up',   'mandi_range': '\u20b94,800 - \u20b95,300',  'icon': 'fa-chart-line'},
        {'crop': 'Tobacco',       'category': 'Cash Crops', 'msp': '\u20b94,200 / Quintal',   'trend': '-0.5%',  'status': 'down', 'mandi_range': '\u20b93,800 - \u20b94,600',  'icon': 'fa-chart-line'},
        {'crop': 'Rubber',        'category': 'Cash Crops', 'msp': '\u20b918,000 / Quintal',  'trend': '+9.1%',  'status': 'up',   'mandi_range': '\u20b917,000 - \u20b919,000', 'icon': 'fa-chart-line'},
        # Oilseeds
        {'crop': 'Groundnuts',    'category': 'Oilseeds',   'msp': '\u20b96,783 / Quintal',   'trend': '+6.1%',  'status': 'up',   'mandi_range': '\u20b96,400 - \u20b97,100',  'icon': 'fa-droplet'},
        {'crop': 'Mustard',       'category': 'Oilseeds',   'msp': '\u20b95,650 / Quintal',   'trend': '+4.8%',  'status': 'up',   'mandi_range': '\u20b95,400 - \u20b95,900',  'icon': 'fa-droplet'},
        {'crop': 'Soybeans',      'category': 'Oilseeds',   'msp': '\u20b94,892 / Quintal',   'trend': '-1.2%',  'status': 'down', 'mandi_range': '\u20b94,500 - \u20b94,950',  'icon': 'fa-droplet'},
        {'crop': 'Sunflower',     'category': 'Oilseeds',   'msp': '\u20b97,280 / Quintal',   'trend': '+5.5%',  'status': 'up',   'mandi_range': '\u20b97,000 - \u20b97,600',  'icon': 'fa-droplet'},
        {'crop': 'Sesame',        'category': 'Oilseeds',   'msp': '\u20b99,267 / Quintal',   'trend': '+6.9%',  'status': 'up',   'mandi_range': '\u20b98,900 - \u20b99,700',  'icon': 'fa-droplet'},
        {'crop': 'Castor',        'category': 'Oilseeds',   'msp': '\u20b97,424 / Quintal',   'trend': '+4.3%',  'status': 'up',   'mandi_range': '\u20b97,100 - \u20b97,800',  'icon': 'fa-droplet'},
        {'crop': 'Safflower',     'category': 'Oilseeds',   'msp': '\u20b95,800 / Quintal',   'trend': '+3.1%',  'status': 'up',   'mandi_range': '\u20b95,600 - \u20b96,200',  'icon': 'fa-droplet'},
        # Plantation
        {'crop': 'Coffee',        'category': 'Plantation', 'msp': '\u20b918,500 / Quintal',  'trend': '+11.3%', 'status': 'up',   'mandi_range': '\u20b917,000 - \u20b920,000', 'icon': 'fa-mug-hot'},
        {'crop': 'Tea',           'category': 'Plantation', 'msp': '\u20b920,000 / Quintal',  'trend': '+4.8%',  'status': 'up',   'mandi_range': '\u20b918,000 - \u20b922,000', 'icon': 'fa-mug-hot'},
        {'crop': 'Coconut',       'category': 'Plantation', 'msp': '\u20b93,200 / Quintal',   'trend': '+7.5%',  'status': 'up',   'mandi_range': '\u20b93,000 - \u20b93,500',  'icon': 'fa-mug-hot'},
        {'crop': 'Cashew',        'category': 'Plantation', 'msp': '\u20b915,000 / Quintal',  'trend': '+8.2%',  'status': 'up',   'mandi_range': '\u20b914,000 - \u20b916,000', 'icon': 'fa-mug-hot'},
        # Fruits
        {'crop': 'Mango',         'category': 'Fruits',     'msp': '\u20b93,000 / Quintal',   'trend': '+6.3%',  'status': 'up',   'mandi_range': '\u20b92,000 - \u20b94,000',  'icon': 'fa-apple-whole'},
        {'crop': 'Banana',        'category': 'Fruits',     'msp': '\u20b91,350 / Quintal',   'trend': '+3.8%',  'status': 'up',   'mandi_range': '\u20b9900 - \u20b91,800',    'icon': 'fa-apple-whole'},
        {'crop': 'Orange',        'category': 'Fruits',     'msp': '\u20b93,200 / Quintal',   'trend': '+5.1%',  'status': 'up',   'mandi_range': '\u20b92,500 - \u20b94,000',  'icon': 'fa-apple-whole'},
        {'crop': 'Apple',         'category': 'Fruits',     'msp': '\u20b96,000 / Quintal',   'trend': '+9.4%',  'status': 'up',   'mandi_range': '\u20b94,000 - \u20b98,000',  'icon': 'fa-apple-whole'},
        {'crop': 'Grapes',        'category': 'Fruits',     'msp': '\u20b95,000 / Quintal',   'trend': '+7.2%',  'status': 'up',   'mandi_range': '\u20b94,000 - \u20b96,000',  'icon': 'fa-apple-whole'},
        {'crop': 'Pomegranate',   'category': 'Fruits',     'msp': '\u20b98,500 / Quintal',   'trend': '+10.5%', 'status': 'up',   'mandi_range': '\u20b97,000 - \u20b910,000', 'icon': 'fa-apple-whole'},
        {'crop': 'Papaya',        'category': 'Fruits',     'msp': '\u20b91,600 / Quintal',   'trend': '+4.7%',  'status': 'up',   'mandi_range': '\u20b91,000 - \u20b92,200',  'icon': 'fa-apple-whole'},
        {'crop': 'Watermelon',    'category': 'Fruits',     'msp': '\u20b9900 / Quintal',     'trend': '+3.1%',  'status': 'up',   'mandi_range': '\u20b9600 - \u20b91,200',    'icon': 'fa-apple-whole'},
        {'crop': 'Guava',         'category': 'Fruits',     'msp': '\u20b92,200 / Quintal',   'trend': '+5.6%',  'status': 'up',   'mandi_range': '\u20b91,500 - \u20b93,000',  'icon': 'fa-apple-whole'},
        {'crop': 'Pineapple',     'category': 'Fruits',     'msp': '\u20b92,800 / Quintal',   'trend': '+6.8%',  'status': 'up',   'mandi_range': '\u20b92,000 - \u20b93,500',  'icon': 'fa-apple-whole'},
        {'crop': 'Jackfruit',     'category': 'Fruits',     'msp': '\u20b91,950 / Quintal',   'trend': '+4.2%',  'status': 'up',   'mandi_range': '\u20b91,400 - \u20b92,500',  'icon': 'fa-apple-whole'},
        {'crop': 'Litchi',        'category': 'Fruits',     'msp': '\u20b912,500 / Quintal',  'trend': '+12.0%', 'status': 'up',   'mandi_range': '\u20b910,000 - \u20b915,000', 'icon': 'fa-apple-whole'},
        {'crop': 'Lemon',         'category': 'Fruits',     'msp': '\u20b93,500 / Quintal',   'trend': '+8.3%',  'status': 'up',   'mandi_range': '\u20b92,500 - \u20b94,500',  'icon': 'fa-apple-whole'},
        # Vegetables
        {'crop': 'Potato',        'category': 'Vegetables', 'msp': '\u20b91,750 / Quintal',   'trend': '+8.0%',  'status': 'up',   'mandi_range': '\u20b91,400 - \u20b92,100',  'icon': 'fa-carrot'},
        {'crop': 'Tomato',        'category': 'Vegetables', 'msp': '\u20b91,900 / Quintal',   'trend': '+11.2%', 'status': 'up',   'mandi_range': '\u20b91,200 - \u20b92,600',  'icon': 'fa-carrot'},
        {'crop': 'Onion',         'category': 'Vegetables', 'msp': '\u20b92,300 / Quintal',   'trend': '+12.4%', 'status': 'up',   'mandi_range': '\u20b91,800 - \u20b92,800',  'icon': 'fa-carrot'},
        {'crop': 'Cauliflower',   'category': 'Vegetables', 'msp': '\u20b91,600 / Quintal',   'trend': '+5.3%',  'status': 'up',   'mandi_range': '\u20b91,200 - \u20b92,000',  'icon': 'fa-carrot'},
        {'crop': 'Cabbage',       'category': 'Vegetables', 'msp': '\u20b91,300 / Quintal',   'trend': '+3.9%',  'status': 'up',   'mandi_range': '\u20b9900 - \u20b91,700',    'icon': 'fa-carrot'},
        {'crop': 'Brinjal',       'category': 'Vegetables', 'msp': '\u20b91,900 / Quintal',   'trend': '+6.7%',  'status': 'up',   'mandi_range': '\u20b91,400 - \u20b92,400',  'icon': 'fa-carrot'},
        {'crop': 'Lady Finger',   'category': 'Vegetables', 'msp': '\u20b92,600 / Quintal',   'trend': '+4.5%',  'status': 'up',   'mandi_range': '\u20b92,000 - \u20b93,200',  'icon': 'fa-carrot'},
        {'crop': 'Chilli',        'category': 'Vegetables', 'msp': '\u20b911,000 / Quintal',  'trend': '+9.8%',  'status': 'up',   'mandi_range': '\u20b98,000 - \u20b914,000', 'icon': 'fa-carrot'},
        {'crop': 'Pumpkin',       'category': 'Vegetables', 'msp': '\u20b91,250 / Quintal',   'trend': '+2.8%',  'status': 'up',   'mandi_range': '\u20b9900 - \u20b91,600',    'icon': 'fa-carrot'},
        # Spices
        {'crop': 'Black Pepper',  'category': 'Spices',     'msp': '\u20b938,500 / Quintal',  'trend': '+13.5%', 'status': 'up',   'mandi_range': '\u20b935,000 - \u20b942,000', 'icon': 'fa-pepper-hot'},
        {'crop': 'Cardamom',      'category': 'Spices',     'msp': '\u20b91,20,000 / Quintal','trend': '+18.2%', 'status': 'up',   'mandi_range': '\u20b91,00,000 - \u20b91,40,000', 'icon': 'fa-pepper-hot'},
        {'crop': 'Ginger',        'category': 'Spices',     'msp': '\u20b97,000 / Quintal',   'trend': '+15.4%', 'status': 'up',   'mandi_range': '\u20b95,000 - \u20b99,000',  'icon': 'fa-pepper-hot'},
        {'crop': 'Turmeric',      'category': 'Spices',     'msp': '\u20b915,000 / Quintal',  'trend': '+22.1%', 'status': 'up',   'mandi_range': '\u20b912,000 - \u20b918,000', 'icon': 'fa-pepper-hot'},
        {'crop': 'Garlic',        'category': 'Spices',     'msp': '\u20b96,000 / Quintal',   'trend': '+7.6%',  'status': 'up',   'mandi_range': '\u20b94,000 - \u20b98,000',  'icon': 'fa-pepper-hot'},
        {'crop': 'Coriander',     'category': 'Spices',     'msp': '\u20b97,738 / Quintal',   'trend': '+4.2%',  'status': 'up',   'mandi_range': '\u20b97,200 - \u20b98,500',  'icon': 'fa-pepper-hot'},
        {'crop': 'Cumin',         'category': 'Spices',     'msp': '\u20b930,000 / Quintal',  'trend': '+28.4%', 'status': 'up',   'mandi_range': '\u20b925,000 - \u20b935,000', 'icon': 'fa-pepper-hot'},
        {'crop': 'Fenugreek',     'category': 'Spices',     'msp': '\u20b95,250 / Quintal',   'trend': '+5.9%',  'status': 'up',   'mandi_range': '\u20b94,500 - \u20b96,000',  'icon': 'fa-pepper-hot'},
    ]
    categories = sorted(set(item['category'] for item in msp_data))
    return render(request, 'mandi_rates.html', {'msp_data': msp_data, 'categories': categories})
