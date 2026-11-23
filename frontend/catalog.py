ROLES = {"top":"Верх","bottom":"Низ","outer":"Верхняя одежда","shoes":"Обувь","dress":"Платье","accessory":"Аксессуар"}
SEASONS = {"all":"Всесезонное","summer":"Лето","winter":"Зима","demi":"Межсезонье"}
STYLES = {"casual":"Повседневный","formal":"Деловой","sport":"Спортивный"}
EMOJI = {"top":"👕","bottom":"👖","outer":"🧥","shoes":"👟","dress":"👗","accessory":"👜"}
TRANSLATIONS = {"Shirts":"Рубашка","Tshirts":"Футболка","Tops":"Топ","Sweaters":"Свитер",
 "Sweatshirts":"Свитшот","Jackets":"Куртка","Jeans":"Джинсы","Trousers":"Брюки",
 "Shorts":"Шорты","Skirts":"Юбка","Dresses":"Платье","Casual Shoes":"Повседневная обувь",
 "Sports Shoes":"Кроссовки","Formal Shoes":"Туфли","Sandals":"Сандалии","Heels":"Туфли на каблуке",
 "Flip Flops":"Шлёпанцы","Booties":"Ботинки","Apparel":"Одежда","Footwear":"Обувь",
 "Accessories":"Аксессуары","Men":"Мужское","Women":"Женское","Unisex":"Унисекс",
 "Boys":"Для мальчиков","Girls":"Для девочек","Casual":"Повседневное","Formal":"Деловое",
 "Sports":"Спортивное","Party":"Для вечеринок","Home":"Домашнее","Travel":"Для путешествий",
 "Smart Casual":"Смарт-кэжуал","Ethnic":"Этническое","Winter":"Зима","Summer":"Лето",
 "Fall":"Осень","Spring":"Весна","Black":"Чёрный","White":"Белый","Brown":"Коричневый",
 "Blue":"Синий","Red":"Красный","Beige":"Бежевый","Green":"Зелёный","Grey":"Серый",
 "Pink":"Розовый","Navy Blue":"Тёмно-синий","Yellow":"Жёлтый","Multi":"Разноцветный",
 "Innerwear":"Нижнее бельё","Topwear":"Верх","Bottomwear":"Низ","Shoes":"Обувь"}
def label(value):
    return TRANSLATIONS.get(value,value)
def infer_role(labels):
    article=labels.get("articleType","")
    if article in ("Dresses","Sarees","Jumpsuit"): return "dress"
    if labels.get("masterCategory")=="Footwear": return "shoes"
    if article in ("Jeans","Trousers","Shorts","Skirts","Leggings","Track Pants","Jeggings"): return "bottom"
    if article in ("Jackets","Rain Jacket","Blazers","Waistcoat"): return "outer"
    if labels.get("masterCategory")=="Accessories": return "accessory"
    return "top"
def demo_items():
    base = [
        ("demo_shirt","Белая рубашка","top","all","formal"),
        ("demo_sweater","Бежевый свитер","top","winter","casual"),
        ("demo_jeans","Синие джинсы","bottom","all","casual"),
        ("demo_coat","Пальто","outer","demi","formal"),
        ("demo_sneakers","Светлые кроссовки","shoes","all","casual"),
        ("demo_boots","Коричневые ботинки","shoes","winter","casual")]
    return [dict(item_id=i,name=n,role=r,season=s,style=t,available=True,open_shoes=False,
                 manual=True,image=None,source="manual_example") for i,n,r,s,t in base]
