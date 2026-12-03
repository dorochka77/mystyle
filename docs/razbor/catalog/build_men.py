import json
ALL=["oval","round","square","heart","diamond","oblong"]
def h(id,name,length,tex,fits,avoid,effort,thin,desc,why):
    return dict(id=id,name_ru=name,category="cut",gender="male",length=length,textures=tex,fits_face_shapes=fits,avoid_face_shapes=avoid,effort=effort,ok_for_thin_hair=thin,description=desc,why=why)
S,W,C=["straight"],["wavy"],["curly"]
cuts=[
h("m_crew","Короткая стрижка «крю»","short",["straight","wavy"],["oval","round","square","heart"],["oblong"],1,True,"Короткие бока, чуть длиннее сверху, без чёлки.","Чистая линия, не требует укладки, подчёркивает скулы."),
h("m_buzz","Под машинку","short",["straight","wavy","curly"],["oval","square"],["round","heart","diamond"],1,True,"Ровная короткая длина по всей голове.","Открывает лицо и подчёркивает его форму, подходит при хорошей форме черепа."),
h("m_fade_classic","Классический фейд с зачёсом","short",["straight","wavy"],["oval","square","heart","diamond"],[],2,True,"Бока плавно сходят на нет, сверху зачёс набок.","Универсальная чёткая форма, добавляет высоту и собранность."),
h("m_fade_textured","Фейд с текстурным верхом","short",["straight","wavy"],["oval","round","square","diamond","oblong"],[],2,True,"Бока короткие, сверху рваные пряди без укладки.","Объём сверху вытягивает округлое лицо."),
h("m_quiff","Квифф","medium",["straight","wavy"],["oval","round","square","heart"],["oblong"],3,False,"Объём спереди и зачёс вверх, бока короче.","Высота спереди визуально вытягивает лицо."),
h("m_pompadour","Помпадур","medium",["straight","wavy"],["oval","round","square"],["oblong","diamond"],4,False,"Высокий объём сверху, бока подстрижены ближе.","Вертикаль и аккуратность, нужна ежедневная укладка."),
h("m_side_part","Боковой пробор","short",["straight","wavy"],["oval","round","square","heart","diamond"],[],2,True,"Чёткий пробор, волосы зачёсаны набок.","Делает силуэт собранным, асимметрия смягчает прямые линии."),
h("m_slick_back","Зачёс назад","medium",["straight","wavy"],["oval","square","diamond"],["round","oblong"],3,False,"Волосы уложены назад, бока короче.","Открывает лоб и скулы, лучше смотрится на выраженных чертах."),
h("m_caesar","Цезарь с короткой чёлкой","short",["straight","wavy","curly"],["oblong","oval","diamond","heart"],["round"],1,True,"Короткая ровная чёлка вперёд, бока короче.","Чёлка укорачивает высокий лоб и баланс по длине лица."),
h("m_french_crop","Французский кроп","short",["straight","wavy","curly"],["oval","round","square","oblong","diamond"],[],2,True,"Короткие бока и текстурная чёлка поверх.","Мягкая линия лба, не требует сложной укладки."),
h("m_textured_crop","Текстурный кроп","short",["straight","wavy"],["oval","round","square","oblong"],[],2,True,"Рваная чёлка и короткие бока.","Добавляет текстуру, скрывает лоб, подходит тонким волосам."),
h("m_ivy","Айви-лига","short",["straight","wavy"],["oval","square","heart","diamond"],["round"],2,True,"Классическая короткая с пробором, аккуратнее обычной.","Строгая, чистая линия, подходит офису."),
h("m_medium_flow","Средняя длина с волной","medium",["wavy","curly"],["oval","square","heart","diamond","oblong"],[],2,True,"Волосы до ушей и ниже, естественная волна.","Смягчает острые углы и добавляет ширину у висков."),
h("m_long_natural","Длинные естественные волосы","long",["straight","wavy","curly"],["oval","square","heart","round"],["oblong"],3,False,"Длина ниже плеч, без жёсткой формы.","Рамка вокруг лица, смягчает жёсткие линии."),
h("m_man_bun","Пучок","long",["straight","wavy"],["oval","square","diamond"],["round","heart"],3,False,"Волосы собраны в пучок на макушке.","Открывает лицо и скулы."),
h("m_curly_top","Кудри сверху с коротким низом","short",["curly"],["oval","round","square","heart","diamond"],[],2,True,"Кудри оставлены сверху, бока коротко.","Естественная текстура и объём сверху."),
h("m_curly_medium","Кудри средней длины","medium",["curly"],["oval","square","oblong","heart","diamond"],["round"],2,True,"Кудри на длину до подбородка.","Добавляют ширину и смягчают удлинённое лицо."),
h("m_taper","Тейпер","short",["straight","wavy","curly"],["oval","round","square","heart","diamond","oblong"],[],2,True,"Бока и затылок плавно укорочены, верх оставлен.","Мягче фейда, подходит на каждый день."),
h("m_undercut","Андеркат","medium",["straight","wavy"],["oval","square","heart","diamond"],["oblong"],3,False,"Бока и затылок коротко, верх длиннее.","Чёткий контраст, высота сверху."),
h("m_bro_flow","Волосы до ушей с чёлкой","medium",["straight","wavy"],["oval","oblong","heart","diamond","square"],["round"],2,True,"Чёлка на лоб, волосы закрывают уши.","Скрывает лоб, смягчает линию скул."),
h("m_butch","Бач-кат","short",["straight","wavy"],["oval","square"],["round","heart","diamond"],1,True,"Очень короткие бока, чуть длиннее сверху.","Подчёркивает форму головы и лица."),
h("m_comb_over","Комб-овер","short",["straight","wavy"],["oval","round","square","heart"],[],2,True,"Бока коротко, верх зачёсан набок с чётким пробором.","Классика, добавляет собранности."),
h("m_messy_fringe","Небрежная чёлка","medium",["straight","wavy"],["oval","oblong","diamond","square"],["round"],2,True,"Рваная чёлка, немного длиннее по бокам.","Скрывает высокий лоб, добавляет лёгкость."),
h("m_surfer","Сёрфер","medium",["wavy","curly"],["oval","square","oblong","heart"],["round"],2,True,"Волны средней длины, зачёс назад или набок.","Естественная лёгкость и объём у висков."),
]
beards=[
dict(id=i,name_ru=n,category="beard",gender="male",description=d,fits_face_shapes=f,avoid_face_shapes=a,needs_density=nd,why=w)
for i,n,d,f,a,nd,w in [
("b_stubble","Лёгкая щетина","Щетина 2-4 мм.",ALL,[],"low","Придаёт структуру подбородку и смягчает контуры, не мешает форме лица."),
("b_short_boxed","Короткая борода с чёткой линией","Борода 1-2 см, линия по скулам и шее.",["oval","round","heart","oblong"],[],"mid","Добавляет ширины подбородку и собирает силуэт."),
("b_full","Полная борода","Густая борода по всему подбородку и щекам.",["oval","round","heart","diamond"],["square"],"high","Скрывает узкий подбородок и добавляет массы лицу."),
("b_goatee","Эспаньолка","Борода только на подбородке и усы.",["round","oval"],["oblong","diamond"],"mid","Удлиняет лицо визуально, сужает округлые щёки."),
("b_chinstrap","Бородка по линии челюсти","Узкая полоса вдоль челюсти.",["round","oval","heart"],["oblong"],"mid","Подчёркивает челюсть и углы."),
("b_mustache","Усы","Аккуратные усы без бороды.",["oval","square","oblong"],["round","heart"],"low","Подчёркивают центр лица и визуально смягчают прямые линии."),
("b_circle","Круговая борода","Усы и бородка, соединённые вокруг рта.",["oval","square","oblong","diamond"],[],"mid","Собирает центр лица, добавляет акцент на нижнюю часть."),
("b_ducktail","Борода уточкой","Короткая по бокам, на подбородке выступает вперёд.",["round","oval","square"],["oblong"],"high","Удлиняет подбородок и добавляет вертикаль."),
]]
json.dump(cuts,open("haircuts-men.json","w"),ensure_ascii=False,indent=1)
json.dump(beards,open("beards-men.json","w"),ensure_ascii=False,indent=1)
FSM={
"oval":("Любые стрижки подойдут. Выбирай по образу и по тому, сколько времени хочешь тратить на укладку.","Любые воротники и вырезы, любая оправа очков."),
"round":("Добавь высоту сверху и короткие бока. Избегай объёма по бокам и круглых форм.","V-вырез, рубашки с отложным воротником. Угловатые и прямоугольные оправы. Избегай высокой горловины и круглых оправ."),
"square":("Смягчай углы: боковой пробор, лёгкая текстура. Избегай слишком жёстких геометричных форм.","Круглый вырез, мягкие воротники. Круглые и овальные оправы."),
"heart":("Добавь объём внизу: средняя длина по бокам, чёлка набок. Избегай объёма на макушке.","Воротники с шалью, рубашки с мягким воротом. Овальные оправы с низкой посадкой."),
"diamond":("Добавь ширины на лбу и подбородке: чёлка, лёгкая волна. Избегай сильно зачёсанных назад волос.","Рубашки с широкими воротниками, шалевые кардиганы. Овальные оправы, кошачий глаз."),
"oblong":("Убери высоту сверху, добавь ширину по бокам: чёлка, волна. Избегай высоких зачёсов.","Широкие воротники, объёмные вязаные свитера. Крупные круглые или квадратные оправы."),
}
fs=json.load(open("face-shapes.json"))
out=[]
for s in fs:
    a,b=FSM[s["id"]]; out.append(dict(id=s["id"],name_ru=s["name_ru"],signs=s["signs"],hair_rule=a,clothing_rule=b,gender="male"))
json.dump(out,open("face-shapes-men.json","w"),ensure_ascii=False,indent=1)
print(len(cuts),len(beards))
