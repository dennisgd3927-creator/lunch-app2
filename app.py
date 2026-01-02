# -*- coding: utf-8 -*-
import streamlit as st
import google.generativeai as genai
import pandas as pd
import os
import base64
from datetime import datetime, timedelta
from PIL import Image
from io import BytesIO

# --- 基礎設定與環境檢查 ---
st.set_page_config(page_title="辦公室點餐系統", layout="wide")

# 讀取 API KEY
if "GEMINI_API_KEY" in st.secrets:
    genai.configure(api_key=st.secrets["GEMINI_API_KEY"])
else:
    st.error("錯誤：請在 Streamlit Secrets 中設定 GEMINI_API_KEY")

# 建立儲存資料夾
if not os.path.exists("menu_images"):
    os.makedirs("menu_images")

# --- 資料載入與儲存函數 ---
def load_csv(file_name, columns):
    if os.path.exists(file_name):
        return pd.read_csv(file_name)
    return pd.DataFrame(columns=columns)

def save_csv(df, file_name):
    df.to_csv(file_name, index=False, encoding="utf-8-sig")

# 初始化 CSV 資料庫
restaurants_df = load_csv("restaurants.csv", ["id", "name", "image_path"])
menu_items_df = load_csv("menu_items.csv", ["res_id", "item", "price"])
orders_df = load_csv("orders.csv", ["date", "user", "res_name", "item", "price", "qty", "total"])

# --- 側邊欄：使用者登入與切換 ---
st.sidebar.title("🍱 辦公室點餐系統")

# 使用者選單
all_users = sorted(orders_df["user"].unique().tolist()) if not orders_df.empty else []
login_type = st.sidebar.radio("登入方式", ["選擇現有帳號", "建立新帳號"])

if login_type == "選擇現有帳號" and all_users:
    current_user = st.sidebar.selectbox("請選擇你的姓名", all_users)
else:
    current_user = st.sidebar.text_input("請輸入你的姓名")

st.sidebar.divider()
page = st.sidebar.radio("功能選單", ["我要點餐", "個人記帳本", "今日訂單彙整", "餐廳管理(OCR)"])

# --- 邏輯判斷：今日餐廳狀態 ---
today_str = datetime.now().strftime("%Y-%m-%d")
today_orders = orders_df[orders_df["date"] == today_str]
today_res_name = today_orders["res_name"].iloc[0] if not today_orders.empty else None

# --- 分頁功能開始 ---

# 1. 餐廳管理 (OCR 辨識)
if page == "餐廳管理(OCR)":
    st.header("🏪 餐廳管理與菜單辨識")
    
    with st.form("add_restaurant"):
        new_res_name = st.text_input("餐廳名稱")
        menu_file = st.file_uploader("上傳菜單照片", type=["jpg", "png", "jpeg"])
        submit_res = st.form_submit_button("啟動 AI 辨識菜單")
        
        if submit_res and new_res_name and menu_file:
            # 儲存圖片
            img_path = f"menu_images/{new_res_name}.png"
            img = Image.open(menu_file)
            img.save(img_path)
            
            # Gemini OCR 辨識
            with st.spinner("AI 正在閱讀菜單..."):
                model = genai.GenerativeModel('gemini-1.5-flash')
                prompt = """你是一個專業的菜單辨識助手。請列出圖片中所有的餐點品項與價格。
                格式請務必統一為：品項名稱,價格 (例如: 排骨飯,100)。
                每一行一個品項，不要有其他廢話。"""
                response = model.generate_content([prompt, img])
                
                # 更新餐廳表
                new_res_row = pd.DataFrame([{"id": len(restaurants_df), "name": new_res_name, "image_path": img_path}])
                restaurants_df = pd.concat([restaurants_df, new_res_row], ignore_index=True)
                save_csv(restaurants_df, "restaurants.csv")
                
                # 解析內容並更新菜單表
                new_items = []
                for line in response.text.split('\n'):
                    if ',' in line:
                        parts = line.split(',')
                        if len(parts) >= 2:
                            item_name = parts[0].strip()
                            try:
                                price = int(''.join(filter(str.isdigit, parts[1])))
                                new_items.append({"res_id": len(restaurants_df)-1, "item": item_name, "price": price})
                            except: continue
                
                new_menu_df = pd.DataFrame(new_items)
                menu_items_df = pd.concat([menu_items_df, new_menu_df], ignore_index=True)
                save_csv(menu_items_df, "menu_items.csv")
                st.success(f"辨識完成！已建立餐廳：{new_res_name}")

    # 顯示現有餐廳與手動編輯
    st.subheader("現有餐廳清單")
    st.dataframe(restaurants_df)

# 2. 我要點餐
elif page == "我要點餐":
    st.header(f"🥢 歡迎點餐, {current_user if current_user else '請先輸入姓名'}")
    
    if restaurants_df.empty:
        st.warning("目前資料庫中沒有餐廳，請先至餐廳管理新增。")
    else:
        # 今日餐廳邏輯
        can_change_res = True if today_orders.empty else False
        
        if can_change_res:
            selected_res_name = st.selectbox("請選擇今日餐廳 (你是今天第一位！)", restaurants_df["name"])
        else:
            selected_res_name = today_res_name
            st.info(f"今日餐廳已選定為：**{selected_res_name}**")
            if st.button("更換今日餐廳 (僅在無人點餐時可用)"):
                st.warning("目前已有訂單，無法更換餐廳。")

        # 顯示餐廳菜單與圖片
        res_info = restaurants_df[restaurants_df["name"] == selected_res_name].iloc[0]
        res_id = res_info["id"]
        
        col1, col2 = st.columns([1, 2])
        with col1:
            if os.path.exists(res_info["image_path"]):
                st.image(res_info["image_path"], caption="菜單縮圖", use_column_width=True)
                with st.expander("🔍 點擊放大菜單"):
                    st.image(res_info["image_path"])

        with col2:
            res_menu = menu_items_df[menu_items_df["res_id"] == res_id]
            if "order_cart" not in st.session_state:
                st.session_state.order_cart = {}

            st.subheader("點餐清單")
            for _, row in res_menu.iterrows():
                item_key = row["item"]
                current_qty = st.session_state.order_cart.get(item_key, 0)
                
                c1, c2, c3, c4 = st.columns([3, 1, 1, 1])
                c1.write(f"**{row['item']}** (${row['price']})")
                if c2.button("-", key=f"minus_{item_key}"):
                    st.session_state.order_cart[item_key] = max(0, current_qty - 1)
                    st.rerun()
                c3.write(f"{st.session_state.order_cart.get(item_key, 0)}")
                if c4.button("+", key=f"plus_{item_key}"):
                    st.session_state.order_cart[item_key] = current_qty + 1
                    st.rerun()
            
            if st.button("🚀 確認送出點餐", type="primary"):
                if not current_user:
                    st.error("請在側邊欄輸入你的姓名後再送出。")
                else:
                    new_entries = []
                    for item, qty in st.session_state.order_cart.items():
                        if qty > 0:
                            price = res_menu[res_menu["item"] == item]["price"].values[0]
                            new_entries.append({
                                "date": today_str, "user": current_user, "res_name": selected_res_name,
                                "item": item, "price": price, "qty": qty, "total": price * qty
                            })
                    if new_entries:
                        orders_df = pd.concat([orders_df, pd.DataFrame(new_entries)], ignore_index=True)
                        save_csv(orders_df, "orders.csv")
                        st.session_state.order_cart = {}
                        st.success("點餐成功！")
                        st.rerun()

# 3. 今日訂單彙整與統計
elif page == "今日訂單彙整":
    st.header(f"📊 今日訂單統計 ({today_str})")
    if today_orders.empty:
        st.write("目前尚無訂單。")
    else:
        st.subheader("今日點餐細目")
        st.dataframe(today_orders[["user", "item", "price", "qty", "total"]])
        
        st.divider()
        st.subheader("📋 餐廳統計清單 (方便打電話)")
        summary = today_orders.groupby("item")["qty"].sum().reset_index()
        st.table(summary)
        
        total_amt = today_orders["total"].sum()
        st.metric("今日總收款金額", f"${total_amt}")

# 4. 個人記帳本
elif page == "個人記帳本":
    st.header(f"💰 {current_user} 的消費統計")
    if not current_user:
        st.warning("請先輸入或選擇姓名。")
    else:
        user_orders = orders_df[orders_df["user"] == current_user].copy()
        user_orders["date"] = pd.to_datetime(user_orders["date"])
        
        now = datetime.now()
        this_week = user_orders[user_orders["date"] > (now - timedelta(days=7))]
        this_month = user_orders[user_orders["date"] > (now - timedelta(days=30))]
        
        c1, c2 = st.columns(2)
        c1.metric("本週消費總額", f"${this_week['total'].sum()}")
        c2.metric("本月消費總額", f"${this_month['total'].sum()}")
        
        st.subheader("所有歷史消費紀錄")
        st.dataframe(user_orders.sort_values("date", ascending=False))