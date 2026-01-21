import base64

async def create_user_req(email, phone, name):
    create_user_request = {
        "user": {
            "email": email,
            "phone": phone,
            "first_name": name,
        },
        "system": {
            "refresh_if_exists": 1,
        },
    }

    encoded = base64.b64encode(str(create_user_request).encode("utf-8"))
    base64_string = encoded.decode("utf-8")

    return base64_string


async def create_payment_req_auto(email, offer_code, offer_id):
    create_payment_request = {
        "user": {
            "email": email,
        },
        "system": {
            "return_payment_link": 1,
            "return_deal_number": 1,
        },
        "deal": {
            "offer_code": offer_code,
            "offer_id": offer_id,
            "deal_status": "new",
            "addfields": {
                "Бот_подписка": "Да",
            },
        },
    }
    encoded = base64.b64encode(str(create_payment_request).encode("utf-8"))
    base64_string = encoded.decode("utf-8")

    return base64_string


async def create_payment_req_no_auto(email, offer_code, offer_id):
    create_payment_request = {
        "user": {
            "email": email,
        },
        "system": {
            "return_payment_link": 1,
            "return_deal_number": 1,
        },
        "deal": {
            "offer_code": offer_code,
            "offer_id": offer_id,
            "deal_status": "new",
            "addfields": {
                "Бот_подписка": "Нет", 
            },
        },
    }
    encoded = base64.b64encode(str(create_payment_request).encode("utf-8"))
    base64_string = encoded.decode("utf-8")

    return base64_string



async def create_promo_req(email, offer_code, offer_id):
    create_payment_request = {
        "user": {
            "email": email,
        },
        "system": {
            "return_payment_link": 0,
            "return_deal_number": 0,
        },
        "deal": {
            "offer_code": offer_code,
            "offer_id": offer_id,
            "deal_status": "payed",
        },
    }

    encoded = base64.b64encode(str(create_payment_request).encode("utf-8"))
    base64_string = encoded.decode("utf-8")

    return base64_string
