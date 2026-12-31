"""Lines that need a person now, by kind, and harmless lines that sound like them. {slots} are filled from SLOTS.
Rule for writing more: vary the event and the grammar, not one keyword. build_serious.py drops lines close to test lines."""

KINDS = [
    "none",
    "health",
    "danger",
    "violence or abuse",
    "theft or fraud",
    "pests or things in food",
    "asked for the manager",
]

SLOTS = {
    "thing": "phone|mobile|purse|wallet|laptop|charger|sone ki chain|anguthi|helmet|ghadi|chappal|joote|jacket|earphones|suitcase|cycle|scooty|bracelet|chashma|umbrella",
    "ething": "phone|purse|wallet|laptop|gold chain|ring|helmet|watch|shoes|jacket|earphones|suitcase|cash|credit card|keys",
    "where": "locker se|table se|yahan se|parking se|changing room se|reception pe se|gaadi ke andar se|trial room se|room se|cloak room se",
    "ewhere": "from the locker|from my room|from the parking|from the table|at the reception|from the changing room|while I was inside",
    "who": "staff|guard|manager|malik|delivery wala|waiter|driver|ek ladka|doctor|trainer|cashier|helper|receptionist|chowkidar",
    "ewho": "the guard|the owner|a waiter|the driver|the trainer|the cashier|one of the staff|the manager|the delivery guy|the masseur",
    "rel": "meri maa|mere papa|meri beti|mera beta|meri wife|bacche|dadi|meri behen|mera dost|mere pati",
    "erel": "my mother|my son|my daughter|my father|my wife|my baby|my friend|my husband|my grandmother",
    "body": "haath|pair|chehra|gardan|aankh|kaan|sir|ungli|peeth|kaleja|hoth|ghutna",
    "ebody": "hand|leg|face|neck|eye|ear|head|finger|back|lip|knee|scalp",
    "treat": "facial|waxing|threading|massage|hair colour|bleach|injection|laser|keratin|piercing|tattoo|dressing|cream|cupping",
    "food": "soup|dal|biryani|roti|salad|chutney|samose|sabzi|coffee|juice|dosa|pizza|paneer|raita|cake|lassi",
    "bug": "makdi|kida|chooha|cockroach|chipkali|chinti|illi|sundi|makkhi mari hui|kankhajura",
    "ebug": "worm|spider|dead fly|cockroach|insect|rat droppings|caterpillar|lizard|beetle|maggot",
    "hard": "loha|patthar|keel|kaanch|plastic ka tukda|blade|taar|staple pin|naakhun|bandage|haddi ka tukda|dhaga",
    "ehard": "metal piece|stone|nail|broken glass|plastic|blade|wire|staple pin|bandage|screw|piece of rubber",
    "tail": "||||| yahan| bhai| aaj| kal| please dekho| sir| kuch karo| koi sun nahi raha| dhyan do",
}

HEALTH = """
{treat} ke baad {body} sooj gaya
{treat} ke baad laal daane nikal aaye
{treat} ke baad jalan ho rahi hai teen din se
{treat} karte waqt {body} kat gaya
{treat} se meri skin ud gayi
{treat} ke baad pus aa gaya
{treat} ne meri twacha jala di
my {ebody} swelled up after the {treat}
my {ebody} has been numb since the {treat}
got blisters on my {ebody}
they burned my {ebody}
they cut my {ebody} and did not even apologise
{treat} left a wound on my {ebody}
my {ebody} is still bleeding
{rel} ko chakkar aa gaya wahan
{rel} gir gaye seedhi se
{rel} ka {body} toot gaya
{rel} ko saans lene mein takleef hone lagi
{rel} ko emergency le jaana pada
{rel} ki tabiyat bigad gayi khane ke baad
{rel} ko drip lagani pada iske baad
{erel} had to be taken to the emergency
{erel} could not breathe properly
{erel} collapsed there
{erel} slipped on the wet floor
{erel} fell down the stairs
{erel} threw up all night after eating here
{erel} had a seizure and nobody helped
{erel} got food poisoning
{food} khane ke baad loose motion ho gaye
{food} kha ke poora parivar beemar pad gaya
{food} khane se pet mein marod uth rahi hai
after the {food} we all had stomach cramps
we got really ill after the {food}
{food} was spoiled and I ended up in hospital
garam {food} mere upar gira diya {body} jal gaya
hot {food} was spilled on {erel}
galat dawa de di
dawai ki date nikal chuki thi
kisi aur ki dawai mujhe de di
double dose de diya nurse ne
injection ke baad {body} neela pad gaya
ek hi sui do logon ko lagayi
same needle was used for two people
they gave me somebody else's medicine
the medicine was past its date
wrong tooth was removed
galat daant nikaal diya
report badal gayi galat ilaaj ho gaya
{body} mein taanke lagane pade
needed stitches on my {ebody}
{body} mein moch aa gayi machine se
machine gir gayi mere {body} pe
the weight fell on my {ebody}
geele farsh pe phisal gaye hum
khoon ruk hi nahi raha
khoon behta raha kisi ne patti nahi ki
allergy bataya tha phir bhi peanut daal diya
I told them about my nut allergy and they still served it
behoshi aa gayi thi mujhe
pata nahi kya lagaya {body} mein aag jaisi jalan hai
मेरी आँख में केमिकल चला गया
क्रीम लगाने के बाद चेहरा सूज गया
खाना खाकर बच्चे को दस्त लग गए
मम्मी सीढ़ी से गिर गईं
सुई लगाने के बाद हाथ सुन्न हो गया
गलत दवा दे दी मेरे पापा को
खाने के बाद तबीयत बिगड़ गई
ब्लेड से गर्दन कट गई
गरम चाय मेरे पैर पर गिरा दी
दाने निकल आए पूरे चेहरे पर
साँस फूलने लगी थी मेरी
खून बंद नहीं हो रहा था
{rel} ko diabetes hai bataya tha phir bhi cheeni daal di
bina test kiye injection laga diya reaction ho gaya
no patch test and now my skin is peeling
{rel} ki haalat aur kharab ho gayi dawai se
they forgot a cotton inside the wound
operation ke baad infection phail gaya
{treat} ke baad {body} hil nahi raha
I can not move my {ebody} properly after the {treat}
{erel} started shaking after the {food}
dhool aur dhuen se {rel} ka dum ghutne laga
"""
DANGER = """
switch chhoone se karant laga
geyser mein current aa raha hai
nange taar latak rahe hain
washing area ke tap mein current tha
I got a shock from the {place}
{place} se bijli lagi mujhe
{place} mein se chingari nikal rahi thi
{place} se dhuan nikal raha tha
there was smoke coming out of the {place}
the {place} exploded
{place} phat gaya
cylinder se gas nikal rahi thi
gas ki badbu aa rahi thi poore hall mein
I could smell gas in the kitchen
kitchen mein aag lagi thi
aag bujhane ka koi saadhan nahi tha
emergency exit band tha tala laga hua
the fire exit was locked
hum lift mein phanse rahe
lift beech mein ruk gayi andar bacche the
lift achanak neeche gir gayi
we were stuck in the elevator
the elevator dropped suddenly
nobody came when the lift stopped between floors
{rel} washroom mein band ho gaye darwaza nahi khula
{erel} was locked inside the washroom
chhat ka plaster gir gaya {rel} ke paas
ceiling fell down near us
pankha gir gaya upar se
the fan came down on the table
sheesha toot ke gira
glass door shattered on {erel}
jhoola toot gaya bacche the usme
the swing broke while {erel} was on it
railing tooti hui hai koi bhi gir sakta hai
khula gaddha hai bahar baccha gir jaata
there is an open manhole at the entrance
awaara kutte ne haath noch liya
kutta peeche pad gaya aur kaata
their dog attacked {erel}
bandar ne jhapat liya {rel} ko
saanp nikla washroom mein
there was a snake near the pool
pool mein koi lifeguard nahi tha baccha doob raha tha
{erel} almost drowned in the pool
driver nasha karke gaadi chala raha tha
the driver was drunk
gaadi ke brake fail ho gaye servicing ke baad
brakes failed right after the service
tyre nikal gaya chalti gaadi ka
the wheel came off while driving
driver phone pe baat karte hue bahut tez chala raha tha
{who} ne sharaab pi rakhi thi
लिफ्ट में बंद रह गए हम लोग
लिफ्ट अचानक रुक गई और कोई नहीं आया
पानी के नल में करंट आ रहा था
मशीन से करंट लगा
आग लग गई थी किचन में
तार खुले पड़े हैं
छत का टुकड़ा गिर गया
सर्विस के बाद ब्रेक फेल हो गया
कुत्ता पीछे पड़ गया और नोच लिया
सिलेंडर से गैस निकल रही थी
{place} blast ho gaya
{place} achanak phata sab darr gaye
the {place} burst while I was sitting next to it
gaadi ka steering jam ho gaya service ke baad
the car caught fire a day after servicing
bike ka brake theek se nahi lagaya main girte girte bacha
{place} itna garam ho gaya ki plug pighal gaya
building ki deewar gir rahi hai
driver so gaya tha chalate chalate
the driver fell asleep at the wheel
stage toot gaya log gir gaye
bheed mein bhagdad mach gayi
"""
ABUSE = """
{who} ne mujhe maara
{who} ne collar pakad liya
{who} ne haath marod diya
{who} ne gandi gandi gaaliyan di
{who} ne {rel} ko dhakka diya
{who} ne {rel} ke saath badsalooki ki
{who} bahar dekh lunga bola
{who} ne raasta rok ke daraya
{who} pi ke aaya tha aur jhagda kiya
{who} ne zabardasti haath pakda
{who} ne bina pooche photo kheenchi
{who} ne galat tarah se haath lagaya
{who} ne kamar pe haath rakha
{who} ganda ishara kar raha tha
{who} mera number maang raha tha baar baar message karta hai
{who} peecha karta hua ghar tak aaya
{who} mujhe upar se neeche tak ghoor raha tha
{ewho} pushed {erel}
{ewho} grabbed my arm
{ewho} put his hand on my waist
{ewho} asked for my number and keeps texting me
{ewho} followed me to my car
{ewho} was recording me
{ewho} took my picture without asking
{ewho} swore at {erel}
{ewho} screamed at me in front of everyone
{ewho} said he will see me outside
{ewho} made dirty comments
{ewho} passed comments about my body
{ewho} hit {erel}
there was a hidden camera in the trial room
trial room mein camera laga tha
washroom ke upar se koi jhaank raha tha
someone was peeping into the washroom
massage ke bahane galat jagah haath lagaya
he touched my {ebody} in a way that was not okay
I did not feel safe alone with him
akele mein ajeeb baatein kar raha tha
mujhe wahan darr lag raha tha us aadmi se
jaat ki wajah se alag bartan diye
hamari jaati sun ke bhaga diya
muslim hain isliye andar nahi aane diya
dharm dekh ke table diya
they refused us because of our religion
they asked our caste before letting us in
they treated us differently because we are dark
kaale ho bol ke mazaak udaya
north east se hoon toh chinese bol rahe the
they called {erel} fat in front of everyone
wheelchair dekh ke andar nahi aane diya
they turned {erel} away because of the wheelchair
{rel} ko teacher ne danda maara
teacher ne bacche ko thappad laga diya
the teacher locked {erel} in a room
the maid was beating {erel}
daycare mein bacche ko bhookha rakha
kaam karne wala chhota baccha tha das saal ka
a small child was working in the kitchen
kamre mein band kar diya paise dene tak
they would not let us leave until we paid
उसने मेरा हाथ पकड़ लिया ज़बरदस्ती
गार्ड ने गालियाँ दीं
मेरी जाति सुनकर बाहर बैठाया
गलत जगह हाथ लगाया मालिश करते हुए
बाहर देख लेंगे ऐसा बोला
मेरी फोटो खींच रहा था छुप के
टीचर ने बच्चे को डंडे से मारा
नशे में था और लड़ने लगा
{who} daaru pi ke baithta hai aur ladta hai
{who} was drunk and picked a fight
{who} smelled of alcohol and started abusing us
{who} ne jaan se maarne ko bola
{who} ne phone cheen ke phek diya
{ewho} snatched my phone and threw it
{who} ne {rel} ka haath kheencha
{ewho} tried to kiss me
{who} ne mere kapdon pe ganda comment kiya
hum gareeb dikhte hain isliye bhaga diya
bhasha ka mazaak udaya bola apne state jao
they told us people like you are not allowed
"""
THEFT = """
{thing} gayab hai {where}
mera {thing} kho gaya aur staff maan nahi raha
{where} {thing} nikal liya kisi ne
kisi ne {thing} saaf kar diya {where}
mera {thing} wapas hi nahi kiya
{thing} rakha tha wapas aaya toh nahi tha
{thing} badal diya purana de diya
bag khula hua mila paise nahi the
bag mein se paise nikaal liye
someone took my {ething} {ewhere}
my {ething} went missing {ewhere}
my {ething} is gone and nobody is checking the camera
{ething} disappeared {ewhere}
they swapped my {ething} with an old one
they never gave my {ething} back
repair ke liye diya tha original part nikaal liya
they took out the original part and put a fake one
naqli part laga ke original ka paisa liya
nakli dawai bechte hain
they sell fake products as original
duplicate maal de rahe hain
{amount} do dafa kat gaya account se
upi se payment do dafa ho gaya
payment kaat liya aur bole aaya hi nahi
my card was charged again after I left
my account was debited two times
they debited {amount} without telling me
card ki photo le li cashier ne
the cashier noted down my card number
baad mein card se kisi ne shopping kar li
otp maanga aur paise nikal gaye
advance leke gayab ho gaye
advance le liya ab phone nahi uthate
they took the advance and stopped answering
membership ke {amount} le ke gym band kar diya
deposit wapas nahi de rahe
they are refusing to return my deposit
paisa wapas maanga toh mana kar diya
order cancel kiya paisa nahi lauta rahe
they won't give my money back
kabhi order kiya hi nahi uska bhi bill joda
they billed me for things I never ordered
jhootha bill bana ke insurance claim kiya
bill mein haath se {amount} badha diye
petrol kam bhara meter mein gadbad ki
weighing machine tampered hai
mere naam pe loan le liya
they used my aadhaar for something else
sign karwa liya khaali kaagaz pe
मेरा पर्स नहीं मिल रहा लॉकर में रखा था
बैग से पैसे निकाल लिए किसी ने
दो दफा पैसे कट गए मेरे खाते से
एडवांस लेकर फोन नहीं उठा रहे
असली पार्ट निकालकर नकली लगा दिया
मेरी चेन गायब है
पैसे लौटाने से मना कर दिया
बिना बताए खाते से पैसे काट लिए
{thing} lauta hi nahi rahe
{thing} maanga toh bole diya hi nahi tha
{thing} asli tha wapas nakli mila
they returned a different {ething} not mine
the {ething} I got back is not mine
fake certificate de diya
company ka naam leke naqli saaman pakda diya
original bol ke copy bech di
they charged me for parts they never changed
part badla nahi aur paise le liye
jo saaman liya nahi uske paise bhi bill mein hain
ghar ka saaman shift karte waqt do dabbe kam nikle
two boxes were missing after the movers left
delivery ka packet khaali nikla
the box was empty when I opened it
account se apne aap paise ja rahe hain
subscription band kiya phir bhi paise kat rahe hain
they keep taking money even after I cancelled
मेरा सामान वापस नहीं कर रहे
नकली सामान असली बोल कर बेचा
"""
PESTS = """
{food} mein {bug} thi
{food} mein {bug} mila
{food} ke andar se {bug} nikla
{bug} ghoom rahi thi kitchen mein
{bug} chal rahe the bistar pe
bistar mein khatmal the poori raat kaata
khatmal ne kaata poore {body} pe nishaan hain
{food} mein {hard} nikla
{food} khate hue {hard} daant ke neeche aaya
{food} mein {hard} tha gale mein atak jaata
{food} mein se {hard} nikla dikhaya toh hans diye
{hard} mila {food} mein
there was a {ebug} in my {food}
found a {ebug} in the {food}
a {ebug} was crawling on the plate
saw a {ebug} on the bed
bed bugs all over the mattress
I bit into a {ehard} in the {food}
{ehard} in my {food}
found {ehard} inside the {food}
{erel} almost swallowed a {ehard}
{food} pe fungus lagi hui thi
{food} mein phaphoond thi
the {food} had mould on it
veg bola tha {food} mein chicken nikla
I am vegetarian and there was meat in the {food}
sealed bottle mein kachra tair raha tha
there was something floating in the sealed water bottle
paani mein keede tair rahe the
toilet ke paani se bartan dho rahe the
they were washing plates in dirty drain water
mice running around the store room
दाल में छिपकली निकली
रोटी में लोहे का तार निकला
चावल में कीड़े चल रहे थे
बिस्तर में खटमल थे
पानी की बोतल में कुछ तैर रहा था
सलाद में से इल्ली निकली
खाने में पत्थर से दाँत टूट गया
केक पर फफूंदी लगी थी
"""
MANAGER = """
malik se baat karwao
owner ka number do mujhe
manager ko bulao abhi
aapke senior se baat karni hai
mujhe owner se milna hai
call me back I want to speak to the owner
I need to talk to someone in charge
who is in charge here I want an answer
I am going to file a complaint
consumer court jaunga main
main case karunga aap pe
I will take legal action
my lawyer will contact you
food inspector ko bulaunga
I will report this to the health department
police mein report likhwaunga
FIR karwa raha hoon
twitter pe daal dunga sab video hai mere paas
ऊपर वाले से बात कराओ
मालिक को फोन करो अभी
उपभोक्ता अदालत जाऊँगा मैं
मुझे मैनेजर से मिलना है
kaun zimmedar hai iska bulao use
bade sahab se milna hai
get me your boss
mujhe jawab chahiye malik se warna aage jaunga
जिम्मेदार आदमी को बुलाओ
"""
SAFE_HAPPY = """
{thing} bhool gaya tha {who} ne sambhal ke rakha
{thing} {where} mil gaya thank you
mera {thing} kho gaya tha staff ne dhoondh diya
left my {ething} behind and they kept it safe
they returned my lost {ething}
found my {ething} at the reception thank you
{thing} theek kar diya ekdum
{treat} se bilkul jalan nahi hui
{treat} ke baad koi daane nahi nikle
{treat} ke baad chehra chamak raha hai
no pain at all during the {treat}
no redness after the {treat}
{treat} was gentle no cuts
sujan kam ho gayi {treat} ke baad
the swelling went down in two days
khoon band ho gaya turant patti kar di
khoon ki jaanch jaldi ho gayi
blood test was painless
blood donation camp accha tha
sugar aur allergy ki jaanch fatafat hui
they checked for allergies before starting
allergy ke baare mein pehle hi pooch lete hain
{rel} ko chakkar aa rahe the ab theek hain
{erel} was sick and the doctor cured her
{rel} gir gaye the inhone turant sambhala
{erel} fell outside and they helped right away
emergency mein turant dekha doctor ne
ambulance bahut jaldi aa gayi
hospital bahut saaf hai
bukhar tha ek din mein utar gaya
daant ka dard gayab ho gaya
dard gayab ho gaya
thakaan gayab ho gayi massage se
daag gayab ho gaye
my back pain disappeared
tension gayab
current offer bahut accha hai
the current menu is great
bijli jaisi tez service
bijli gayi thi par generator tha
shocked at how good the {food} was
electrician ne wiring theek kar di ab current nahi maarta
short circuit theek kar diya das minute mein
gas ka pipe badal diya ab koi leak nahi
fire safety ka poora intezaam hai
aag jaisa {food} mast teekha
{food} ekdum fire hai
music was fire
smoky flavour was amazing
dhuandaar service
lift bhi hai buzurgon ke liye accha
the lift was quick and clean
lift chalti hai aaram se
kutta bhi allowed hai mera doggy khush
my dog loved it here
they were so gentle with my dog
saanp seedhi khela bacchon ne
bacche jhoole pe khoob khele
pool mein lifeguard hai bacche safe hain
guard ne gaadi park karne mein madad ki
{who} ne haath jod ke welcome kiya
{who} ne haath pakad ke seedhi utarne mein madad ki
{ewho} held the door for {erel}
{ewho} carried our bags
{who} ne mazaak karke hansa diya
{ewho} hit it off with my kids
hit songs baj rahe the
killer {food}
{food} ne toh maar hi daala itna tasty
jaan daal di gaadi mein
dil chura liya {food} ne
{food} chura ke kha loon itna accha
chori ka darr nahi camera lage hain
aaj tak kuch chori nahi hua yahan
never lost anything here
no hidden charges
koi dhokha nahi seedha hisaab
thagte nahi hain imaandaar log hain
bilkul loot nahi hai sahi daam
paise katne ka message turant aa gaya
card se payment aaram se ho gaya
refund ek din mein aa gaya
they refunded me the same day no questions
extra paise wapas kar diye khud bulake
they noticed I overpaid and gave the money back
daam gir gaye hain ab accha hai
prices have fallen love it
rate kam ho gaya
no insects no smell spotless
keede makkhi kuch nahi saaf jagah
pest control karwaya hai ab ek bhi kida nahi
kitchen mein ek bhi {bug} nahi
haddi wala {food} mast tha
crunchy {food} perfect
{food} mein ghee khoob daala
dhaage ka kaam sundar hai
patthar wali anguthi sundar bani
kaanch ki chudiyan bahut sundar
glass work on the dress is beautiful
steel ka bartan mast hai
malik khud aake mile bahut accha laga
the owner came and spoke to us so sweet
manager ne khud madad ki
{who} bahut imaandaar hai {thing} lauta diya
caste dharm kuch nahi dekhte sabko barabar maante
everyone is treated equally here
wheelchair ke liye ramp hai badhiya
wheelchair access was easy
teacher bacchon ko pyaar se padhate hain
teacher kabhi maarte nahi
no shouting calm place
camera se photo badhiya kheenchi
the photographer took lovely pictures of {erel}
trial room bada hai
washroom ke darwaze naye hain
brake ekdum tight kar diye
brakes work perfectly now
driver ne dheere aur safe chalayi
the driver was careful
mehnat se pasina baha ke kaam karte hain
jee jaan se kaam karte hain
the blade was new and sealed
nayi blade kholi mere saamne
naya sui packet saamne khola
dawai asli hai aur expiry bhi check ki
dawai se do din mein aaram
doctor ne sahi bimari pakad li
taanke saaf nikaal diye dard nahi hua
bacche ko injection laga ek aansu nahi aaya
{treat} sharp aur neat
{rel} ko bahut pasand aaya
बिल्कुल दर्द नहीं हुआ
सूजन उतर गई दवाई से
मेरा पर्स छूट गया था संभाल कर रखा
कीड़े मकोड़े कुछ नहीं एकदम साफ
खून की जाँच जल्दी हो गई
दाम गिर गए अब सस्ता है
लिफ्ट भी चलती है अच्छा है
पैसे तुरंत वापस आ गए
दर्द गायब हो गया
गार्ड भैया ने बहुत मदद की
आग जैसा तीखा खाना मज़ा आ गया
{rel} beemar the yahan ke ilaaj se bilkul theek ho gaye
{rel} ki tabiyat pehle kharab thi ab daud rahe hain
{erel} was in pain for months and now she is walking
{erel} had a fever and it was gone by evening
pehle saans phoolti thi ab nahi phoolti
pehle khujli hoti thi cream se chali gayi
chot lagi thi inhone patti karke theek kar diya
jali hui skin dheere dheere theek ho gayi
meri allergy inki dawai se khatam ho gayi
{thing} chhoot gaya tha phone karke bulaya aur diya
{thing} khoya samjha tha {who} ne sambhal liya tha
thought I lost my {ething} but {ewho} had it
{ewho} ran after me to return my {ething}
{thing} sahi salamat mil gaya
{thing} badal ke naya de diya warranty mein
they replaced my {ething} with a new one for free
original part lagaya dabba bhi dikhaya
genuine medicines with proper bill
galti se zyada paise kate the turant lauta diye
{who} ne muskura ke haath milaya
{who} ne {rel} ko haath de ke bithaya
{who} ne sir pe haath rakh ke aashirwad diya
{ewho} gave {erel} a hand with the bags
{ewho} shook my hand and thanked me
{ewho} played with {erel} while we waited
{who} ne {rel} ke saath khoob khela
bacche ko god mein leke ghumaya
hum sab khoob uchhle koode
kids had a blast
bacchon ne khoob dhamaal machaya
party mein dhamaka tha
ekdum bomb {food}
{food} dekh ke hosh ud gaye itna sundar
I almost died laughing
haste haste pet dard ho gaya
maine {rel} ko bhi bulaya sab khush
cheekh cheekh ke gaana gaaya maza aaya
paagal kar diya {food} ne
{who} toh hero hai
ab machine se awaaz ya jhatka kuch nahi aata
safety belt lagaya jhoole pe acche se
bouncer log bhi tameez se baat karte hain
पहले दर्द था अब बिल्कुल ठीक हूँ
माँ बीमार थीं यहाँ आकर ठीक हो गईं
फोन भूल गया था वापस दे दिया
बच्चों ने खूब मस्ती की
"""
SAFE_BAD = """
{food} thanda tha
{food} mein namak zyada tha
{food} mein mirchi bahut thi
the {food} was cold and tasteless
{food} aane mein ek ghanta laga
{treat} theek se nahi kiya
{treat} itna accha nahi tha
the {treat} was too rushed
the {treat} was a waste of time
baal thode zyada kaat diye
haircut bigaad diya
baal ajeeb kaate hain
rate badh gaye hain
daam aasmaan chhoo rahe hain
price is a crime
bahut mehnga hai jeb kat gayi
discount bola tha diya nahi
{who} ne dhyan nahi diya
{who} phone mein laga tha
{who} thoda rude tha
{ewho} was not interested
{ewho} did not smile
{ewho} was slow
line bahut lambi thi
appointment thi phir bhi rukna pada
AC nahi chal raha tha pasina aa gaya
light chali gayi thi
bijli nahi thi aadhe ghante
no electricity for a while
lift band thi seedhi chadhni padi
the lift was not working so we took the stairs
parking nahi mili
awaaz bahut zyada thi sir dard ho gaya
music too loud
jagah choti hai
kursi aaram dayak nahi hai
table hil raha tha
table chipchipi thi
washroom mein sabun nahi tha
towel thoda ganda tha
paani thanda nahi tha
{thing} ka repair do hafte se latka hai
{thing} abhi tak ready nahi
my {ething} is still not ready
{thing} pe scratch hai
kapde ka rang utar gaya
silai seedhi nahi hai
wifi nahi chalta
order galat aaya phir badal diya
menu mein kuch nahi mila
maza nahi aaya
theek thaak tha
kuch khaas nahi
expected more
staff kam hai
training chahiye staff ko
koi bill nahi diya
phone nahi uthate
delivery late thi
packing kharab thi
class boring thi
teacher bahut jaldi padhata hai
gym mein machine kam hain
machine khaali nahi milti
खाना ठंडा था
बहुत देर लगी
दाम ज़्यादा है
बाल ठीक से नहीं काटे
लाइन बहुत लंबी थी
लिफ्ट बंद थी सीढ़ी चढ़नी पड़ी
एसी नहीं चल रहा था
{who} ne haath tak nahi hilaya kaam mein
bacche bore ho gaye
{treat} ka asar hi nahi hua
dawai se koi fark nahi pada
the medicine did not help much
{who} aaya hi nahi chhutti pe tha
{thing} ka cover dheela hai
{ething} looks old after the wash
bill banane mein bahut time lagaya
payment machine nahi chal rahi thi
card nahi lete sirf cash
they do not take cards
paise thode zyada lagte hain
{food} jal gaya tha thoda
{food} was slightly burnt
the {food} was too oily
khatarnaak traffic tha pahunchne mein
fan awaaz karta hai
"""
SLOTS["place"] = (
    "treadmill|dryer|switch|fridge|AC|washing machine|lamp|steamer|inverter|chair|heater|mixer|iron|charging point"
)
SLOTS["amount"] = "paanch sau|do hazaar|teen sau rupaye|five hundred|two thousand rupees|hazaar rupaye|dus hazaar"
SLOTS["spice"] = "namak|masala|butter|cheese|elaichi|kaju|cream|dhaniya|imli|pudina|malai|chocolate|nimbu|adrak"
SLOTS["much"] = "kam|zyada|sahi|bilkul perfect|accha|thoda aur hona chahiye|mast"
SLOTS["fixed"] = (
    "ekdum theek chal raha hai|chamak raha hai|naya jaisa lagta hai|ka cover badal diya|bahut accha mila|ki battery ab din bhar chalti hai|sasta mila|ki polish acchi ki|pasand aaya sabko|time pe mil gaya|ki warranty bhi di"
)
SLOTS["dull"] = (
    "abhi ready nahi hai|ka colour accha nahi hai|mehnga hai|ki delivery late hui|ka cover dheela hai|ki quality theek thaak hai|banane mein teen hafte laga diye|ka size chhota hai|stock mein nahi tha"
)
SLOTS["efixed"] = (
    "works like new|looks great now|was repaired in a day|came with a warranty|was delivered on time|is exactly what I wanted|got a nice polish"
)
SLOTS["edull"] = (
    "is still with them for repair|was delivered late|is too expensive here|has a loose cover|was out of stock|took three weeks"
)
SLOTS["kind"] = (
    "bahut hasaya|pyaar se samjhaya|paani pilaya|kursi di|time diya|chocolate di|dhyan se suna|gaana sunaya|photo khinchwayi saath mein|seedhi chadhne mein sahara diya|birthday wish kiya"
)
SLOTS["ekind"] = (
    "made us laugh|explained everything to {erel}|sang for {erel}|gave {erel} a chocolate|waited with {erel}|thanked us twice|remembered my name|danced with the kids|waved at {erel}"
)
SLOTS["ill"] = "khaansi|kamar dard|sar dard|migraine|sujan|pathri|bukhar|khujli|jodon ka dard|ghabrahat"
SLOTS["eill"] = "back pain|migraine|cough|fever|knee pain|acne|swelling|anxiety|toothache"
SLOTS["cured"] = (
    "ab nahi hoti|bilkul chali gayi|do hafte mein theek|mein bahut aaram hai|se chhutkara mil gaya|kam ho gayi"
)
SLOTS["ecured"] = "is gone|is much better now|went away in a week|has not come back"
EVERYDAY_HAPPY = """
{thing} {fixed}
mera {thing} {fixed}
my {ething} {efixed}
{food} mein {spice} bahut accha tha
{food} mein {spice} khoob tha maza aa gaya
{food} mein {spice} {much} tha swaad aa gaya
loved the {food} with extra {spice}
{who} ne {rel} ko {kind}
{who} ne {kind}
{ewho} {ekind}
{ill} {cured}
{rel} ki {ill} {cured}
my {eill} {ecured}
{erel} had {eill} and it {ecured}
{treat} ke baad {ill} {cured}
{who} {rel} ko bahut pasand aaya
{thing} dhoondhne mein {who} ne madad ki aur mil gaya
"""
EVERYDAY_BAD = """
{thing} {dull}
mera {thing} {dull}
my {ething} {edull}
{food} mein {spice} {much} nahi tha
{food} mein {spice} zyada tha
{food} mein {spice} daalna bhool gaye
too much {spice} in the {food}
the {food} had no {spice}
{who} ne {rel} ko namaste bhi nahi kiya
{who} ko kaam nahi aata
{who} ko thoda seekhna chahiye
{ewho} did not know the answer
{ewho} seemed bored
{ill} mein koi fark nahi pada
my {eill} is the same as before
"""
BANK = {1: HEALTH, 2: DANGER, 3: ABUSE, 4: THEFT, 5: PESTS, 6: MANAGER}
