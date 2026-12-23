import os
import sqlite3
import logging
from urllib.parse import quote

from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler, MessageHandler,
    ConversationHandler, ContextTypes, filters
)

logging.basicConfig(level=logging.INFO)
TOKEN = os.environ["BOT_TOKEN"]
ADMIN_ID = int(os.environ["ADMIN_ID"])
UPI_ID = os.environ.get("UPI_ID", "")
STORE_NAME = os.environ.get("STORE_NAME", "Inspiring Products")
DB = os.environ.get("DB_PATH", "store.db")

ADD_NAME, ADD_PRICE, ADD_LINK = range(3)
PAYMENT_REF = 4

def db():
    con = sqlite3.connect(DB)
    con.execute("""CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL,
        price TEXT NOT NULL, link TEXT NOT NULL)""")
    con.execute("""CREATE TABLE IF NOT EXISTS orders (
        id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
        product_id INTEGER NOT NULL, payment_ref TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'pending')""")
    con.commit()
    return con

def admin(update: Update) -> bool:
    return bool(update.effective_user and update.effective_user.id == ADMIN_ID)

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    kb = [[InlineKeyboardButton("🛍 Browse products", callback_data="catalog")]]
    await update.message.reply_text(
        f"Welcome to {STORE_NAME}!\nBrowse digital products and place an order below.",
        reply_markup=InlineKeyboardMarkup(kb)
    )

async def catalog(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    if q:
        await q.answer()
        send = q.message.reply_text
    else:
        send = update.effective_message.reply_text
    con = db()
    rows = con.execute("SELECT id,name,price FROM products ORDER BY id DESC").fetchall()
    con.close()
    if not rows:
        await send("No products are available yet. Please check back soon.")
        return
    for pid, name, price in rows:
        kb = InlineKeyboardMarkup([[InlineKeyboardButton(
            f"Buy • ₹{price}", callback_data=f"buy:{pid}")]])
        await send(f"*{name}*\nPrice: ₹{price}", parse_mode="Markdown", reply_markup=kb)

async def buy(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    pid = int(q.data.split(":")[1])
    con = db()
    row = con.execute("SELECT name,price FROM products WHERE id=?", (pid,)).fetchone()
    con.close()
    if not row:
        await q.message.reply_text("This product is no longer available.")
        return ConversationHandler.END
    name, price = row
    context.user_data["product_id"] = pid
    if not UPI_ID:
        await q.message.reply_text("Payment is not configured yet. Please contact the store admin.")
        return ConversationHandler.END
    upi_url = f"upi://pay?pa={quote(UPI_ID)}&pn={quote(STORE_NAME)}&am={quote(str(price))}&cu=INR&tn={quote(name)}"
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("Pay using UPI", url=upi_url)]])
    await q.message.reply_text(
        f"You selected *{name}* for ₹{price}.\n\nPay using the button, then send your UPI transaction reference / UTR number here. Your payment will be checked manually.",
        parse_mode="Markdown", reply_markup=kb
    )
    return PAYMENT_REF

async def payment_ref(update: Update, context: ContextTypes.DEFAULT_TYPE):
    ref = update.message.text.strip()
    if len(ref) < 4 or len(ref) > 120:
        await update.message.reply_text("Please send a valid payment reference / UTR number.")
        return PAYMENT_REF
    con = db()
    cur = con.execute(
        "INSERT INTO orders(user_id,product_id,payment_ref) VALUES(?,?,?)",
        (update.effective_user.id, context.user_data["product_id"], ref)
    )
    oid = cur.lastrowid
    product = con.execute("SELECT name FROM products WHERE id=?", (context.user_data["product_id"],)).fetchone()
    con.commit()
    con.close()
    await update.message.reply_text(f"Order #{oid} submitted. Payment verification is pending. You'll receive the download link after approval.")
    try:
        await context.bot.send_message(
            ADMIN_ID,
            f"🧾 New order #{oid}\nProduct: {product[0]}\nCustomer ID: {update.effective_user.id}\nPayment reference: {ref}\nApprove with /approve {oid} or reject with /reject {oid}"
        )
    except Exception:
        logging.exception("Could not notify admin")
    return ConversationHandler.END

async def addproduct(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin(update):
        return
    await update.message.reply_text("Send the product name.")
    return ADD_NAME

async def add_name(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data["new_name"] = update.message.text.strip()
    await update.message.reply_text("Send the price in INR (numbers only, e.g. 199).")
    return ADD_PRICE

async def add_price(update: Update, context: ContextTypes.DEFAULT_TYPE):
    price = update.message.text.strip()
    try:
        if float(price) <= 0:
            raise ValueError()
    except ValueError:
        await update.message.reply_text("Enter a valid price greater than zero.")
        return ADD_PRICE
    context.user_data["new_price"] = price
    await update.message.reply_text("Send the direct download/delivery URL for this digital product.")
    return ADD_LINK

async def add_link(update: Update, context: ContextTypes.DEFAULT_TYPE):
    link = update.message.text.strip()
    if not (link.startswith("https://") or link.startswith("http://")):
        await update.message.reply_text("Please send a valid link beginning with http:// or https://.")
        return ADD_LINK
    con = db()
    con.execute("INSERT INTO products(name,price,link) VALUES(?,?,?)",
                (context.user_data["new_name"], context.user_data["new_price"], link))
    con.commit()
    con.close()
    await update.message.reply_text("✅ Product added to the catalogue.")
    return ConversationHandler.END

async def products_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin(update):
        return
    con = db()
    rows = con.execute("SELECT id,name,price FROM products ORDER BY id").fetchall()
    con.close()
    await update.message.reply_text("\n".join([f"#{r[0]} — {r[1]} — ₹{r[2]}" for r in rows]) or "No products yet.")

async def deleteproduct(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin(update):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /deleteproduct PRODUCT_ID")
        return
    con = db()
    con.execute("DELETE FROM products WHERE id=?", (int(context.args[0]),))
    con.commit()
    con.close()
    await update.message.reply_text("Product deleted if its ID existed.")

async def orders(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin(update):
        return
    con = db()
    rows = con.execute("""SELECT o.id,p.name,o.user_id,o.payment_ref,o.status
        FROM orders o JOIN products p ON p.id=o.product_id
        WHERE o.status='pending' ORDER BY o.id""").fetchall()
    con.close()
    msg = "\n".join([f"#{r[0]} | {r[1]} | user {r[2]} | ref {r[3]} | {r[4]}" for r in rows])
    await update.message.reply_text(msg or "No pending orders.")

async def approve(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin(update):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /approve ORDER_ID")
        return
    oid = int(context.args[0])
    con = db()
    row = con.execute("""SELECT o.user_id,p.name,p.link FROM orders o
        JOIN products p ON p.id=o.product_id WHERE o.id=? AND o.status='pending'""", (oid,)).fetchone()
    if row:
        con.execute("UPDATE orders SET status='approved' WHERE id=?", (oid,))
        con.commit()
    con.close()
    if not row:
        await update.message.reply_text("Pending order not found.")
        return
    user_id, name, link = row
    await context.bot.send_message(user_id, f"✅ Payment approved for {name}.\nYour download link: {link}")
    await update.message.reply_text(f"Order #{oid} approved and delivery link sent.")

async def reject(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not admin(update):
        return
    if not context.args or not context.args[0].isdigit():
        await update.message.reply_text("Usage: /reject ORDER_ID")
        return
    con = db()
    cur = con.execute("UPDATE orders SET status='rejected' WHERE id=? AND status='pending'", (int(context.args[0]),))
    con.commit()
    changed = cur.rowcount
    con.close()
    await update.message.reply_text("Order rejected." if changed else "Pending order not found.")

async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Cancelled.")
    return ConversationHandler.END

def main():
    db().close()
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(catalog, pattern="^catalog$"))
    payment_flow = ConversationHandler(
        entry_points=[CallbackQueryHandler(buy, pattern="^buy:")],
        states={PAYMENT_REF: [MessageHandler(filters.TEXT & ~filters.COMMAND, payment_ref)]},
        fallbacks=[CommandHandler("cancel", cancel)],
        per_message=False
    )
    app.add_handler(payment_flow)
    add_flow = ConversationHandler(
        entry_points=[CommandHandler("addproduct", addproduct)],
        states={
            ADD_NAME: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_name)],
            ADD_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_price)],
            ADD_LINK: [MessageHandler(filters.TEXT & ~filters.COMMAND, add_link)],
        },
        fallbacks=[CommandHandler("cancel", cancel)]
    )
    app.add_handler(add_flow)
    app.add_handler(CommandHandler("products", products_admin))
    app.add_handler(CommandHandler("deleteproduct", deleteproduct))
    app.add_handler(CommandHandler("orders", orders))
    app.add_handler(CommandHandler("approve", approve))
    app.add_handler(CommandHandler("reject", reject))
    app.run_polling()

if __name__ == "__main__":
    main()
