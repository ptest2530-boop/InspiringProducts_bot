# Inspiring Products Telegram Bot

A Telegram storefront for digital products. The bot uses a private `BOT_TOKEN` environment variable and an administrator Telegram user ID.

## Configuration

Set these environment variables in your hosting service:

- `BOT_TOKEN`: a newly generated token from @BotFather. Do not commit it to GitHub.
- `ADMIN_ID`: the numeric Telegram user ID of the store administrator.
- `UPI_ID`: your UPI ID for customer payments.
- `STORE_NAME`: optional store display name.

## Important

GitHub stores the source code; GitHub Actions is not a permanent bot host. Deploy this bot on a service that supports a continuously running Python worker. Add the environment variables there before starting the bot.

## Admin commands

- `/addproduct` — add a digital product interactively.
- `/products` — list products.
- `/deleteproduct` — remove a product.
- `/orders` — view pending payment submissions.
- `/approve ORDER_ID` — approve a manually verified payment and send the saved delivery link.
- `/reject ORDER_ID` — reject a payment submission.

Customers can browse products, view the UPI payment details, submit their payment reference, and receive the delivery link after admin approval.
