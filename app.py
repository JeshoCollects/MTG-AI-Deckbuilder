import streamlit as st
import requests
from PIL import Image
import sqlite3
import time
from google import genai

# Page Configuration
st.set_page_config(page_title="MTG AI Deckbuilder", page_icon="🃏", layout="wide")

st.title("🃏 MTG AI Deckbuilder")

# ---------------------------------------------------------
# DATABASE HELPER FUNCTIONS (SQLite)
# ---------------------------------------------------------
DB_FILE = "collection.db"

def init_db():
    """Initialize SQLite database and create collection table if missing."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS collection (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT UNIQUE,
            mana_cost TEXT,
            type_line TEXT,
            price REAL,
            image_url TEXT,
            quantity INTEGER DEFAULT 1
        )
    ''')
    conn.commit()
    conn.close()

def save_cards_to_db(cards_list):
    """Save or update cards in SQLite database (increments quantity if already exists)."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    for card in cards_list:
        try:
            price_val = float(card.get("price", 0.0))
        except (ValueError, TypeError):
            price_val = 0.0

        c.execute('''
            INSERT INTO collection (name, mana_cost, type_line, price, image_url, quantity)
            VALUES (?, ?, ?, ?, ?, 1)
            ON CONFLICT(name) DO UPDATE SET
                quantity = quantity + 1,
                price = excluded.price,
                image_url = excluded.image_url
        ''', (
            card["name"],
            card.get("mana_cost", "N/A"),
            card.get("type_line", "N/A"),
            price_val,
            card.get("image", card.get("image_url", ""))
        ))
    conn.commit()
    conn.close()

def update_card_quantity(card_name, delta):
    """Adjust quantity of a specific card by delta (+1 or -1). Deletes if quantity reaches 0."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT quantity FROM collection WHERE name = ?", (card_name,))
    row = c.fetchone()
    if row:
        new_qty = row[0] + delta
        if new_qty <= 0:
            c.execute("DELETE FROM collection WHERE name = ?", (card_name,))
        else:
            c.execute("UPDATE collection SET quantity = ? WHERE name = ?", (new_qty, card_name))
    conn.commit()
    conn.close()

def delete_card_from_db(card_name):
    """Delete a card entirely from the collection."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM collection WHERE name = ?", (card_name,))
    conn.commit()
    conn.close()

def get_filtered_collection(search_term="", type_filter="All", sort_by="Name A-Z"):
    """Fetch stored cards from database with search, type filter, and sorting applied."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    query = "SELECT name, mana_cost, type_line, price, image_url, quantity FROM collection WHERE 1=1"
    params = []

    if search_term:
        query += " AND name LIKE ?"
        params.append(f"%{search_term}%")

    if type_filter != "All":
        query += " AND type_line LIKE ?"
        params.append(f"%{type_filter}%")

    if sort_by == "Name A-Z":
        query += " ORDER BY name ASC"
    elif sort_by == "Price (High to Low)":
        query += " ORDER BY price DESC"
    elif sort_by == "Quantity (High to Low)":
        query += " ORDER BY quantity DESC"

    c.execute(query, params)
    rows = c.fetchall()
    conn.close()
    return rows

def get_all_collection():
    """Fetch all stored cards from database without filters."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("SELECT name, mana_cost, type_line, price, image_url, quantity FROM collection ORDER BY name ASC")
    rows = c.fetchall()
    conn.close()
    return rows

def clear_collection_db():
    """Wipe database collection table."""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("DELETE FROM collection")
    conn.commit()
    conn.close()

# Initialize Database on App Launch
init_db()

# Initialize Session State
if "scanned_cards" not in st.session_state:
    st.session_state.scanned_cards = []

# Sidebar for API Configuration
with st.sidebar:
    st.header("⚙️ Settings")
    gemini_api_key = st.text_input("Gemini API Key", type="password", help="Free API key from Google AI Studio")
    st.markdown("---")
    st.markdown("Need a free key? Get one at [aistudio.google.com](https://aistudio.google.com/app/apikey)")

# Main Navigation Tabs
tab1, tab2, tab3, tab4 = st.tabs(["🔍 Card Search", "📸 Binder Scanner", "💾 Local Collection", "🤖 AI Deckbuilder"])

# ---------------------------------------------------------
# TAB 1: SCRYFALL CARD SEARCH
# ---------------------------------------------------------
with tab1:
    st.caption("Phase 1: Live Scryfall Card Search & Explorer")
    col1, col2 = st.columns([1, 2])

    with col1:
        st.subheader("Find a Card")
        card_name = st.text_input("Enter exact card name:", value="Sol Ring")
        search_btn = st.button("Search Card", use_container_width=True)
        random_btn = st.button("🎲 Fetch Random Commander", use_container_width=True)

    with col2:
        card_data = None
        headers = {"User-Agent": "MTGAIDeckbuilder/1.0", "Accept": "application/json"}

        if search_btn and card_name:
            try:
                url = f"https://api.scryfall.com/cards/named?exact={card_name}"
                res = requests.get(url, headers=headers, timeout=5)
                if res.status_code == 200:
                    card_data = res.json()
                else:
                    st.error(f"Card '{card_name}' not found. Try checking spelling!")
            except Exception as e:
                st.error(f"Search request timed out: {e}")

        elif random_btn:
            try:
                url = "https://api.scryfall.com/cards/random?q=is:commander"
                res = requests.get(url, headers=headers, timeout=5)
                if res.status_code == 200:
                    card_data = res.json()
            except Exception as e:
                st.error(f"Random card request timed out: {e}")

        if card_data:
            st.subheader(card_data.get("name"))
            img_col, info_col = st.columns([1, 1])
            
            with img_col:
                img_url = ""
                if "image_uris" in card_data:
                    img_url = card_data["image_uris"]["normal"]
                elif "card_faces" in card_data and "image_uris" in card_data["card_faces"][0]:
                    img_url = card_data["card_faces"][0]["image_uris"]["normal"]
                
                if img_url:
                    st.image(img_url, width=280)
                    
            with info_col:
                st.write(f"**Mana Cost:** {card_data.get('mana_cost', 'N/A')}")
                st.write(f"**Type:** {card_data.get('type_line')}")
                st.write(f"**Price:** ${card_data.get('prices', {}).get('usd', '0.00')}")
                
                oracle_text = card_data.get("oracle_text")
                if not oracle_text and "card_faces" in card_data:
                    oracle_text = card_data["card_faces"][0].get("oracle_text", "")
                    
                st.info(oracle_text if oracle_text else "No oracle text available.")
                
                if st.button("💾 Save Card to Database"):
                    single_card = [{
                        "name": card_data.get("name"),
                        "mana_cost": card_data.get("mana_cost", "N/A"),
                        "type_line": card_data.get("type_line", "N/A"),
                        "price": card_data.get("prices", {}).get("usd", "0.00"),
                        "image": img_url
                    }]
                    save_cards_to_db(single_card)
                    st.success(f"Saved **{card_data.get('name')}** to your local collection database!")

# ---------------------------------------------------------
# TAB 2: BINDER PHOTO SCANNER & SCRYFALL ENRICHMENT
# ---------------------------------------------------------
with tab2:
    st.subheader("📸 Scan Binder Page to Collection")
    st.write("Upload a picture of a binder page or a spread of Magic cards to read card titles automatically using Gemini Vision.")

    uploaded_file = st.file_uploader("Choose a binder photo...", type=["jpg", "jpeg", "png"])

    if uploaded_file is not None:
        scan_col1, scan_col2 = st.columns([1, 2])

        with scan_col1:
            st.image(uploaded_file, caption="Uploaded Binder Page", use_container_width=True)

        with scan_col2:
            st.write("### 🤖 Gemini Vision & Scryfall Lookup")
            
            if not gemini_api_key:
                st.warning("⚠️ Please enter your Gemini API Key in the sidebar on the left to activate scanning.")
            else:
                if st.button("🔍 Scan & Enrich Cards", type="primary", use_container_width=True):
                    status_box = st.empty()
                    status_box.info("⚡ Optimizing photo for fast scanning...")

                    try:
                        clean_api_key = gemini_api_key.strip()
                        client = genai.Client(api_key=clean_api_key)

                        raw_image = Image.open(uploaded_file)
                        raw_image.thumbnail((1600, 1600))

                        prompt = """
                        You are an expert Magic: The Gathering card identifier. 
                        Examine this image of a binder page or cards carefully. 
                        Identify all Magic: The Gathering card names visible in the image.
                        Return ONLY card names separated by a vertical pipe character (|), with no additional commentary, formatting, bullet points, or numbering.
                        Example output format: Sol Ring | Command Tower | Arcane Signet
                        """

                        model_candidates = [
                            "gemini-3.7-flash",
                            "gemini-3.6-flash",
                            "gemini-3.5-flash",
                            "gemini-3.5-flash-lite"
                        ]

                        status_box.info("🤖 1/2 Gemini AI analyzing binder page...")
                        response = None
                        used_model = None
                        errors_logged = []

                        for model_name in model_candidates:
                            try:
                                response = client.models.generate_content(
                                    model=model_name,
                                    contents=[raw_image, prompt]
                                )
                                if response and response.text:
                                    used_model = model_name
                                    break
                            except Exception as err:
                                errors_logged.append(f"{model_name}: {str(err)}")
                                continue

                        if response and response.text:
                            raw_result = response.text.strip()
                            card_names = [c.strip() for c in raw_result.split("|") if c.strip()]

                            status_box.info(f"🌐 2/2 Enriching {len(card_names)} card(s) via Scryfall...")
                            
                            headers = {"User-Agent": "MTGAIDeckbuilder/1.0", "Accept": "application/json"}
                            enriched_cards = []

                            for name in card_names:
                                scry_url = f"https://api.scryfall.com/cards/named?fuzzy={name}"
                                try:
                                    res = requests.get(scry_url, headers=headers, timeout=5)
                                    if res.status_code == 200:
                                        data = res.json()
                                        price = data.get("prices", {}).get("usd") or "0.00"
                                        img_url = ""
                                        if "image_uris" in data:
                                            img_url = data["image_uris"].get("small", "")
                                        elif "card_faces" in data and "image_uris" in data["card_faces"][0]:
                                            img_url = data["card_faces"][0]["image_uris"].get("small", "")

                                        enriched_cards.append({
                                            "name": data.get("name", name),
                                            "mana_cost": data.get("mana_cost", "N/A"),
                                            "type_line": data.get("type_line", "N/A"),
                                            "price": price,
                                            "image": img_url,
                                            "found": True
                                        })
                                    else:
                                        enriched_cards.append({
                                            "name": name,
                                            "mana_cost": "N/A",
                                            "type_line": "N/A",
                                            "price": "0.00",
                                            "image": "",
                                            "found": False
                                        })
                                except Exception:
                                    enriched_cards.append({
                                        "name": name,
                                        "mana_cost": "N/A",
                                        "type_line": "N/A",
                                        "price": "0.00",
                                        "image": "",
                                        "found": False
                                    })

                            st.session_state.scanned_cards = enriched_cards
                            status_box.empty()
                            st.success(f"Scanned & enriched {len(enriched_cards)} card(s) using `{used_model}`!")

                        else:
                            status_box.empty()
                            st.error(f"API Request Failed. Errors encountered: {errors_logged}")

                    except Exception as e:
                        status_box.empty()
                        st.error(f"Error processing image: {str(e)}")

            if st.session_state.scanned_cards:
                st.markdown("---")
                
                total_cards = len(st.session_state.scanned_cards)
                total_val = sum([float(c["price"]) for c in st.session_state.scanned_cards if c["price"] != "N/A"])

                m1, m2 = st.columns(2)
                m1.metric("Total Cards Scanned", f"{total_cards}")
                m2.metric("Estimated Page Value", f"${total_val:.2f} USD")

                if st.button("💾 Save All Scanned Cards to Local Database", type="primary"):
                    save_cards_to_db(st.session_state.scanned_cards)
                    st.success("Successfully saved all scanned cards to SQLite database!")

                st.markdown("### 📋 Enriched Card Details")
                
                cols_per_row = 3
                card_rows = [st.session_state.scanned_cards[i:i + cols_per_row] for i in range(0, len(st.session_state.scanned_cards), cols_per_row)]
                
                for row in card_rows:
                    cols = st.columns(cols_per_row)
                    for idx, c in enumerate(row):
                        with cols[idx]:
                            if c["image"]:
                                st.image(c["image"], width=130)
                            st.markdown(f"**{c['name']}**")
                            st.caption(f"Cost: {c['mana_cost']} | Price: **${c['price']}**")

# ---------------------------------------------------------
# TAB 3: LOCAL COLLECTION DATABASE (SQLite)
# ---------------------------------------------------------
with tab3:
    st.subheader("💾 Saved Collection (SQLite)")
    st.write("View, filter, and manage your saved card collection stored locally on your device.")

    c_btn1, c_btn2, c_btn3 = st.columns([1, 1, 1])

    with c_btn1:
        if st.button("🎲 Add 5 Random Cards (Scryfall Live)"):
            status = st.empty()
            status.info("🌐 Fetching 5 fresh cards from Scryfall...")
            headers = {"User-Agent": "MTGAIDeckbuilder/1.0", "Accept": "application/json"}
            fetched_cards = []

            for _ in range(5):
                try:
                    res = requests.get("https://api.scryfall.com/cards/random", headers=headers, timeout=5)
                    if res.status_code == 200:
                        data = res.json()
                        price = data.get("prices", {}).get("usd") or "0.00"
                        img_url = ""
                        if "image_uris" in data:
                            img_url = data["image_uris"].get("normal", "")
                        elif "card_faces" in data and "image_uris" in data["card_faces"][0]:
                            img_url = data["card_faces"][0]["image_uris"].get("normal", "")

                        fetched_cards.append({
                            "name": data.get("name"),
                            "mana_cost": data.get("mana_cost", "N/A"),
                            "type_line": data.get("type_line", "N/A"),
                            "price": price,
                            "image": img_url
                        })
                    time.sleep(0.1)
                except Exception:
                    continue

            if fetched_cards:
                save_cards_to_db(fetched_cards)
                status.empty()
                st.success("Successfully added 5 new random cards to your database!")
                st.rerun()

    with c_btn2:
        if st.button("🔄 Refresh Database View"):
            st.rerun()

    with c_btn3:
        if st.button("🗑️ Clear Entire Collection", type="secondary"):
            clear_collection_db()
            st.warning("Cleared collection database!")
            st.rerun()

    st.markdown("---")

    all_records = get_all_collection()

    if all_records:
        total_unique = len(all_records)
        total_quantity = sum([row[5] for row in all_records])
        total_value = sum([row[3] * row[5] for row in all_records])

        m1, m2, m3 = st.columns(3)
        m1.metric("Unique Card Titles", f"{total_unique}")
        m2.metric("Total Cards Owned", f"{total_quantity}")
        m3.metric("Total Collection Value", f"${total_value:.2f} USD")

        st.markdown("---")
        
        st.markdown("### 🔍 Search & Filter Collection")
        f_col1, f_col2, f_col3 = st.columns([2, 1, 1])

        with f_col1:
            search_query = st.text_input("Search Card Title:", placeholder="e.g. Sol Ring")

        with f_col2:
            type_filter = st.selectbox(
                "Filter by Type:",
                ["All", "Creature", "Instant", "Sorcery", "Artifact", "Enchantment", "Land", "Planeswalker"]
            )

        with f_col3:
            sort_order = st.selectbox(
                "Sort By:",
                ["Name A-Z", "Price (High to Low)", "Quantity (High to Low)"]
            )

        filtered_records = get_filtered_collection(search_query, type_filter, sort_order)
        st.caption(f"Showing {len(filtered_records)} of {total_unique} unique card titles")

        st.markdown("---")
        st.markdown("### 📋 Stored Cards Library")

        if filtered_records:
            cols_per_row = 4
            card_rows = [filtered_records[i:i + cols_per_row] for i in range(0, len(filtered_records), cols_per_row)]

            for row in card_rows:
                cols = st.columns(cols_per_row)
                for idx, card in enumerate(row):
                    name, mana, type_line, price, img_url, qty = card
                    with cols[idx]:
                        if img_url:
                            st.image(img_url, width=140)
                        st.markdown(f"**{name}**")
                        st.caption(f"{mana} | **${price:.2f}**")
                        st.caption(f"*{type_line}*")

                        q_col1, q_col2, q_col3 = st.columns([1, 1, 1])
                        with q_col1:
                            if st.button("➖", key=f"dec_{name}"):
                                update_card_quantity(name, -1)
                                st.rerun()
                        with q_col2:
                            st.markdown(f"**x{qty}**")
                        with q_col3:
                            if st.button("➕", key=f"inc_{name}"):
                                update_card_quantity(name, 1)
                                st.rerun()
                        
                        if st.button("🗑️ Remove", key=f"del_{name}", use_container_width=True):
                            delete_card_from_db(name)
                            st.rerun()

            st.markdown("---")
            st.markdown("### 📤 Export Filtered Collection")
            
            moxfield_export = "\n".join([f"{qty} {name}" for name, _, _, _, _, qty in filtered_records])
            st.code(moxfield_export, language="text")

        else:
            st.info("No cards found matching your current search/filter criteria.")

    else:
        st.info("Your local collection database is currently empty. Click **'🎲 Add 5 Random Cards (Scryfall Live)'** above to load your database!")

# ---------------------------------------------------------
# TAB 4: AI COMMANDER DECKBUILDER
# ---------------------------------------------------------
with tab4:
    st.subheader("🤖 Collection-Aware AI Commander Deckbuilder")
    st.write("Gemini will analyze cards in your local SQLite database to construct a Commander strategy, highlight synergies, and format output for Moxfield.")

    db_cards = get_all_collection()

    if not db_cards:
        st.warning("⚠️ Your local collection database is empty! Add cards in Tab 3 or scan binder pages in Tab 2 before building a deck.")
    else:
        st.info(f"📦 Currently analyzing **{len(db_cards)} unique card titles** from your local database.")

        deck_col1, deck_col2 = st.columns([1, 2])

        with deck_col1:
            st.markdown("### ⚙️ Strategy Setup")
            commander_choice = st.text_input(
                "Preferred Commander (Optional):", 
                placeholder="e.g. Tsagan, Raider Warlord or leave blank for AI recommendation",
                help="Leave blank if you want Gemini to suggest unique/obscure commanders based on your owned cards."
            )
            
            deck_goal = st.selectbox(
                "Deck Goal / Archetype:",
                ["High-Power Casual (Wins Turns 6-8)", "Obscure/Unique Synergies", "Budget/Sway Heavy", "Aggro / Combat Heavy"]
            )

            build_btn = st.button("🚀 Generate AI Deck & Recommendations", type="primary", use_container_width=True)

        with deck_col2:
            if build_btn:
                if not gemini_api_key:
                    st.error("⚠️ Please enter your Gemini API Key in the left sidebar.")
                else:
                    status = st.empty()
                    status.info("🤖 Gemini is analyzing your collection and constructing strategy...")

                    try:
                        clean_api_key = gemini_api_key.strip()
                        client = genai.Client(api_key=clean_api_key)

                        # Format database inventory for the AI prompt
                        inventory_text = "\n".join([f"- {name} (x{qty}) [{type_line}]" for name, _, type_line, _, _, qty in db_cards])

                        cmd_prompt = commander_choice if commander_choice.strip() else "Suggest 2-3 unique, obscure, or underplayed Commanders that fit this collection."

                        prompt = f"""
                        You are an expert Magic: The Gathering Commander deckbuilding assistant.
                        
                        The user has the following card collection stored in their local database:
                        {inventory_text}

                        Target Commander: {cmd_prompt}
                        Target Playstyle / Goal: {deck_goal}

                        Please output a structured response with:
                        1. **Commander Choice & Strategy Overview**: Explain why this Commander fits the owned cards and how it wins (aiming for straightforward piloting, high-power casual turns 6-8 execution).
                        2. **Cards Included From Owned Collection**: Explicit list of cards from the provided inventory that should be included.
                        3. **Key Synergies & Permanent Advantage**: Highlight how permanent ramp/card advantage pieces tie into the game plan.
                        4. **Recommended Additions (Gap Fillers)**: Essential staples or synergies missing from the owned list to round out 100 cards.
                        5. **Moxfield Import Block**: A clean, plain text box formatted as:
                           1 Card Name
                           1 Another Card Name
                        """

                        model_candidates = [
                            "gemini-3.7-flash",
                            "gemini-3.6-flash",
                            "gemini-3.5-flash",
                            "gemini-3.5-flash-lite"
                        ]

                        response = None
                        used_model = None
                        errors_logged = []

                        for model_name in model_candidates:
                            try:
                                response = client.models.generate_content(
                                    model=model_name,
                                    contents=[prompt]
                                )
                                if response and response.text:
                                    used_model = model_name
                                    break
                            except Exception as err:
                                errors_logged.append(f"{model_name}: {str(err)}")
                                continue

                        status.empty()
                        if response and response.text:
                            st.success(f"Generated deck recommendation using `{used_model}`!")
                            st.markdown(response.text)
                        else:
                            st.error(f"API Request Failed. Errors encountered: {errors_logged}")

                    except Exception as e:
                        status.empty()
                        st.error(f"Error contacting Gemini API: {str(e)}")