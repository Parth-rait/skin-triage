# Data card: openimages_nonskin (Task 11, T11.3 photo set)

Status: **have, staged on the cluster; not in git.** 100 everyday non-skin photos, all CC BY 2.0. **These are not patient data.** T11.3 itself has not been run; see "What it is for".

## What it is for
plan.md Task 11, T11.3: at least 95 of 100 everyday non-skin photos should give `OUT_OF_SCOPE`. The photos are the negative control for the scope measure. They are not used to train, tune, calibrate or test any model, and they are not in any study split.

## Not patient data
The photos are public Flickr photographs taken from the Open Images V7 validation set. They are not clinical photographs and are not from any skin-lesion dataset. The selection excludes photos carrying a person, face, body-part, skin or tattoo label. That exclusion is label-based: it does not prove that no person or skin is visible.

## Source
- Image list (licence, author, title and link per photo): `https://storage.googleapis.com/openimages/2018_04/validation/validation-images-with-rotation.csv`, sha256 `ed93a0e121fe345effdfc7359b848dbc64a1ff6778c8c73563157cb500b33a17`. The V7 list URL returned HTTP 403, so the 2018_04 list was used. It has 41,620 validation IDs, and every row's `License` is `https://creativecommons.org/licenses/by/2.0/` (checked: the distribution of that column is 41,620 of that one value).
- Image-level labels (human-verified): `https://storage.googleapis.com/openimages/v7/oidv7-val-annotations-human-imagelabels.csv`, sha256 `92ddbdfceb3626e044df5e89100b24f6c22a79c1888a4bddd00a6f231d86d56a`. Its 41,620 IDs are the same IDs as the image list.
- Class descriptions (names to MIDs): `https://storage.googleapis.com/openimages/v7/oidv7-class-descriptions.csv`, sha256 `84a4373a0efb7fd6d93fe19b0e7ceb6c1b855c233d13b9b78a9a33655c9fdce3`.
- Images: `https://s3.amazonaws.com/open-images-dataset/validation/<ImageID>.jpg` (the CVDF mirror).
- Stored on the cluster at `/scratch/$USER/triage/raw/openimages_nonskin/`: `images/` (100 JPEG files) and `meta/` (`MANIFEST.csv`, sha256 `63646c15325d549af0a0c4fbcdb2b4c0c78ee15f35a1e9247520b466b9c01d26`, plus the draw and selection files named in the README there). An earlier partial run was moved aside to `images_prev_before_r11c2/` (one file, not in the manifest).

## Licence
Each photo is licensed **CC BY 2.0** (`https://creativecommons.org/licenses/by/2.0/`). Attribution (author, title, source link and licence) is in the table below. The licence is as recorded in the 2018_04 list. It has **not** been re-checked on each Flickr page. CC BY 2.0 permits reuse with attribution; this card does not decide any wider use, and no image leaves the cluster.

## Selection rule
1. Licence exactly `https://creativecommons.org/licenses/by/2.0/`. All 41,620 list rows pass this step.
2. Exclude every image with a positive human-verified label (confidence 1) for any of 23 classes: Person, Man, Woman, Boy, Girl, Child, Human face, Human head, Human body, Human hand, Human arm, Human leg, Human foot, Human ear, Human nose, Human mouth, Human eye, Human hair, Beard, Moustache, Skin, Tattoo, Baby. 11,872 images are excluded and 29,748 are eligible. The V7 vocabulary has no "Human beard" class, so the classes Beard and Moustache are used for facial hair.
3. Seeded draw: sort the eligible IDs, then `shuf --random-source=<(yes 20261221)`. Draw in that order until 100 downloads pass. Stop after 50 consecutive failures or 1,000 draws (neither was reached).

Seed: **20261221**. Result: 100 draws, 100 kept, 0 download failures. The 100 kept IDs are the first 100 draws in the seeded order, in order.

## Integrity
- Build script: `slurm/openimages_build.sh` at commit `9a0a437`, sha256 `49ee78216b04b108c6d8388c1c217f913bec6181464d8f50dd5007d386cee3ef`. This is the version that kept these 100 files. In that version the S3 ETag came from a separate HEAD request, not from the GET that delivered the bytes (review-11 finding F4, fixed later at c8f9fd1). So do not read these 100 files as same-response ETag-checked. The sha256 of each file, recorded in the manifest, is the integrity record.
- Verification job 24218 (CPU, `card_build.py`, log `~/skin-triage-run/task-11-c5/logs/t11c5-card-24218.out`, summary `~/skin-triage-run/task-11-c5/verify.txt`): 100 manifest rows; 100 files on disk; every file's sha256 equals its manifest value; every file has a JPEG header; every licence equals the CC BY 2.0 string; author, title, profile and link equal the source list; no kept ID is in `excluded_ids.txt`; `draws.log` is the start of `shuffled.tsv` in order. Exit 0, 0 errors.
- OriginalMD5 (base64 in the list) agreed for 1 of 100 checked. This is a count only, not a gate: the mirror's files differ from the original Flickr uploads that OriginalMD5 describes (review-11 ruling).

## Limits
- Licence and author are as recorded in the 2018_04 list. They were not checked on Flickr.
- The person and skin exclusion is label-based. It does not prove that no person or skin is visible.
- 100 photos of everyday scenes. They say nothing about phone photos of lesions; that is T11.5, a separate test with its own set.
- Not patient data, and not for any outside service.

## Attribution (one row per photo, from MANIFEST.csv)
Author and title are copied as recorded in the source list, including its HTML escapes (for example `&#x27;`).
| ImageID | sha256 | Licence | Author | Title | Source link |
|---|---|---|---|---|---|
| 6ccc209d5842e1c9 | 7180d1942bac9302a11ff1a967e69747d30aa4524a9283f038a2287c07c32aa3 | CC BY 2.0 | Biodiversity Heritage Library | n174_w1150 | https://c2.staticflickr.com/7/6060/6309771558_754433975b_o.jpg |
| 6ce699ba3a65e521 | 114e956975f2528d9c5fccc44ccdc895273c3ce4556f9ae209448788921709bf | CC BY 2.0 | State Farm | Choice Bus, sponsored by State Farm | https://farm2.staticflickr.com/5564/15256165956_1eaf72b6f4_o.jpg |
| 6a9948ab5db9ef4c | 2c3a115d1c3cec5d453447e2d52fc20df2763be8d7ec93e7b020eacd6db45fbe | CC BY 2.0 | EvelynGiggles | chocolatey fun | https://c5.staticflickr.com/6/5126/5300905138_2fc21baefa_o.jpg |
| 6cdbef9be3464039 | 05f9f413e7a39816dc1d5073a155690ea1a6fa97eed4729ec21dd05699dc7238 | CC BY 2.0 | We have moved! Please visit /highwaysengland | Unearthing the past on A453 widening | https://c2.staticflickr.com/9/8031/8053778025_6e31c53073_o.jpg |
| 15405988635b5842 | 9c7c30c0b7bb6f5407005bcad2cebcec1397289b0ce5cfe10744ca9c471fbe6c | CC BY 2.0 | Droid Gingerbread | Untitled | https://farm3.staticflickr.com/6193/6042572149_07aa7a3373_o.jpg |
| 688e2cfff911a41f | 6147263d056f638557d43a61e6fd6d1036e8b5ec9705be06546e737d7268f9a7 | CC BY 2.0 | apple.white2010 | Standard screen | https://c8.staticflickr.com/5/4107/4986089636_af924f23d8_o.jpg |
| 7629323ed24519ce | debe903d79d8ee185f2c851ad3162c87f41588d0e89017476389c04140abb61c | CC BY 2.0 | Kansir | 100_0628.JPG | https://c7.staticflickr.com/1/38/78896471_230eac9056_o.jpg |
| 006389262f7ba7f1 | 90d392c80c71068850037b77d0d4b61ce22ce15e7cd9f4e8908f356ae2ec4050 | CC BY 2.0 | Steve Cavers | Too many pizzas? Yes. Beef, 'shrooms, onion, garlic, & avocado. | https://farm2.staticflickr.com/3852/14669025680_bf1ec0e606_o.jpg |
| 6ce7d80ee7e1b38e | 4e308dbb7c96288bdc39c26b04d306812a09486ef13cd9d18be68fe62f7aedbb | CC BY 2.0 | Tony Hisgett | Gulfstream N104AR | https://c7.staticflickr.com/6/5522/9341794101_8062b6f7f1_o.jpg |
| 1545c73bdecb3e2f | e707ad2f9a76a4abbc868f667b296002067b55b0f1eb462a87e18d9b15ef6f93 | CC BY 2.0 | M 93: „Dein Nordrhein-Westfalen“ | BMW xDrive40d (E71, Facelift) – Frontansicht, 2. September 2012, Düsseldorf | https://c8.staticflickr.com/9/8448/7916487004_143b81d721_o.jpg |
| 689d7a67bbd1c53c | ef926bc08ae5da12a83b97208ea0517b0e6552df936ae4c2bc1e69b7534d3794 | CC BY 2.0 | Rob Young | Toco Toucan @ Ueno Zoo | https://c5.staticflickr.com/4/3790/9407071695_40e304b402_o.jpg |
| 7644a1f9bd2492ad | 0a187bd0fbd37c5ce592e720dce003c3e546c29925caaab00402aca86d8edd66 | CC BY 2.0 | Saurabh Mishra | Mazda 3s | https://c6.staticflickr.com/1/4/8047119_41012e32dc_o.jpg |
| 6cf48055b8a6bd80 | 914304a46401322dbfdc8740d339d7250d7496236af6e6e88882c2c886d39fe9 | CC BY 2.0 | Phil Roeder | If You Have the Means, I Highly Recommend Picking One Up | https://farm1.staticflickr.com/3896/14729392999_65a3c3588c_o.jpg |
| 6a560b66952c24e3 | dc4ce0ff17cc78db0e0e17c018edecbd2e53f5e08661439c8bfd3912a63df622 | CC BY 2.0 | bengt-re | SAAB 92 | https://farm4.staticflickr.com/5325/8913051846_e2a55e658e_o.jpg |
| 0019308d876736fe | 96c4c0cf75bbcebcbd02038f14397c5a6a902a0edbc81ac4dd02c67ff1e14469 | CC BY 2.0 | Pille | Ingveri-pirni pirukas | https://c7.staticflickr.com/3/2097/2421022071_ba420b8a35_o.jpg |
| 007384da2ed0464f | 88da10742f6b9502005564e17d7e674ad69ad6b94d27f64a7d9fd818ece50955 | CC BY 2.0 | Jerry Gunner | Messerschmitt Me 410A-1-U2 'Horniss' | https://c8.staticflickr.com/3/2453/4014091255_a4ac1e9723_o.jpg |
| 764ce7eedf8b52a5 | 406e070adbd921d1c1cf21582b059d289526605cefd6a8ae4964eaf02a18c433 | CC BY 2.0 | frkstyle | flight | https://farm6.staticflickr.com/3144/2303174668_64311b47d9_o.jpg |
| 6cfdea40be75cff6 | f210a5ac55ec3cb87a1fd99c26113286d43e8fd15f3249b3fa286cf56df68964 | CC BY 2.0 | Meighan O&#x27;Toole | shelley2deet3 | https://farm7.staticflickr.com/2759/4471980314_bb8bbfc7d3_o.jpg |
| 6a609b1468ee3c2f | 83a967e047d855c8cc857c182579a943ce8e79f50868b315a4599f3d09e1917a | CC BY 2.0 | singlestitches | Simple in Pink Baby Bootie | https://c8.staticflickr.com/5/4008/4299503327_10ef40aa73_o.jpg |
| 001ffaceaff5f33f | 87d0d1522a72c416b13cbdafd5f082fd3179f8b907c76b1df763d5815dcf4405 | CC BY 2.0 | VasenkaPhotography | Univerity of Michigan Natural History Museum | https://c8.staticflickr.com/8/7639/16560424508_5f68e6998d_o.jpg |
| 6d101409449a183e | a062e1c8c24ec6ecc7f8cee73e30e389a1c6ec4de12f2aa4161942808d3d7378 | CC BY 2.0 | yo &amp; | GIANT GLIDE R3 | https://c7.staticflickr.com/4/3178/2858046500_59c525b155_o.jpg |
| 6abea2038347d0d9 | 7a98e757e9de5097e19937c2e3d6c2850a24da51f8b1dc7fe801b1b7bd85fac5 | CC BY 2.0 | rumpleteaser | Pitcher Plant | https://c2.staticflickr.com/9/8314/7988067482_e0f8e54745_o.jpg |
| 6d03c50bf9af84f6 | c76058204c0f84fe03444c04d93bbd8d0899e24f2297201ea7f56c969f75d887 | CC BY 2.0 | Mark Engelbrecht | Protecting The Young | https://farm7.staticflickr.com/3883/14982802401_5c7a14ebee_o.jpg |
| 0035c28612c035fd | a290d3f1003301063998ea9d2d7be18c9d4f046d2d5e5f1a6dffbf7b621ae16b | CC BY 2.0 | poida.smith | Pho, Saigon Style | https://c6.staticflickr.com/4/3664/3556377404_40fa448428_o.jpg |
| 6d0ac5fcb50df70b | c90881747cba8811e536223735fd54486a2dff6c23861c43b4c7b8e2e28a4bfa | CC BY 2.0 | Clotee Allochuku | Rolls Royce | https://c4.staticflickr.com/7/6126/5927784491_3fd3826757_o.jpg |
| 6d16c00daebbd676 | 0c9a52fedc9d9f4b1cde856b33bf7566aec1c4a6283f744a5cf2d10826a9f68e | CC BY 2.0 | UBLeiden | IMG_3913 | https://farm7.staticflickr.com/8514/8404283593_2ae2e66f52_o.jpg |
| 6accf54a1471c224 | b1b15cf0617273a8f114b900be2cffe69e2317567deac354aeed9c5574aefae2 | CC BY 2.0 | discutant | Telephone Pole | https://farm5.staticflickr.com/13/20246018_0b0e40db24_o.jpg |
| 6d10e7252b315180 | 2b4b1ca2c8b67f53192e39c853ff3fa4faad3d27c73657961f3725bd1156086c | CC BY 2.0 | Brock Yingling | 035 - Copy | https://farm1.staticflickr.com/4035/4457978363_c249915961_o.jpg |
| 1575f29f66bd71ac | c3d2d03db090d72353f329591b254850b6efacacdc16f50524399cc342e327ca | CC BY 2.0 | Tom Blackman | Would you consider the #FJ #cruiser to be a family vehicle? | https://c5.staticflickr.com/8/7568/15816388117_ecbaf8bcdb_o.jpg |
| 68c7d2a086e1ea33 | fadfb1b95b420ee284a0e53616b2502e436d8d6d72fb9f2aff6457ae93cde4e4 | CC BY 2.0 | edalytical | Qwest Actiontec M1000 DSL Modem | https://farm4.staticflickr.com/5126/5327042791_1f5a2fea0b_o.jpg |
| 767688ffa66ed1b0 | a28da542cba45b3134dd36419f676fa6e3da341a1aee8d9a90f9731ccef7516c | CC BY 2.0 | Donald | Yep, the bottom/ or the Trunk's Belly. | https://farm1.staticflickr.com/3544/3325430959_549c45467b_o.jpg |
| 00991ee13e849b07 | ad1f84b9fe86797fac3ed37ebad1180088e3e2e3c598774e6d21de98e0693b81 | CC BY 2.0 | emdot | calvin was kung fu fighting / this dog was fast as lightning | https://farm8.staticflickr.com/15/19283436_772222a19e_o.jpg |
| 6d18e059b87d3c82 | 002a9e6e023ff4b0a852714fd46bd345e38394f4362d038c6855686e4814f1dc | CC BY 2.0 | Brad Topar | August - September 2014 692 | https://farm3.staticflickr.com/3955/15341695157_1848bdba07_o.jpg |
| 159c27c3fcf6e267 | f4efee9b80f90d5042bcf0ec53d250d28ef10c8c7f844099cc3842bb2b4fb154 | CC BY 2.0 | j bizzie | luggage advice?! want a rollable carry on. Gravis Jetway looked best after quick research. I keep my gear in a separate padded bag. | https://farm8.staticflickr.com/7102/7154587237_bab66c3082_o.jpg |
| 68ce06b52564fa0e | 37b6190d81563e672ac981145ed4db45818f4ecf8d1e302214921708adc338aa | CC BY 2.0 | G. Frank Peterson | 2012 Sitka Sea Otter II.jpg | https://c7.staticflickr.com/9/8056/8132077317_e2d3cea7b0_o.jpg |
| 767f0a7861cabc5b | 270e609377397f11945ab53375d2283a36fe3514180c176770145dc18fdd4a84 | CC BY 2.0 | N.A. Booth | DSC_0124 | https://c4.staticflickr.com/8/7420/9498255352_94afce29fa_o.jpg |
| 6d23db4dd79ef148 | 6a82400ea64ebb5bbfa0052a512a6fd6b99e849ce3b548cc5743cdc593ada25d | CC BY 2.0 | Phil Parker | Stadium | https://c1.staticflickr.com/4/3879/15166190845_365bff027c_o.jpg |
| 6a8e9041186c0ff7 | 5772f2814c261221e0163226ceac53ef011c8d3f04df27278a34ee39f01a1999 | CC BY 2.0 | Luca Nebuloni | Savoury pie with pumpkin and bacon | https://farm8.staticflickr.com/2808/10900969546_6215a8890a_o.jpg |
| 00385794700c832e | c2d7eee72e2f5dd4a6e7f42ce8a5e743ac54376afb19623cf6537d3fd80f1ece | CC BY 2.0 | Duncan Hull | ο μαιντανο : parsley | https://c7.staticflickr.com/7/6044/6233842848_76f650fae6_o.jpg |
| 00a66a9e9d2501e3 | c31ac7c6ccec47e66543e21ec1f0a5fdbbaa9765ab49f3f01572c86b5de2a07a | CC BY 2.0 | spDuchamp | Found Film | https://farm4.staticflickr.com/7065/6967683760_9f6d867549_o.jpg |
| 768b6f700c9b6f72 | ec6610b94e05d18429828c982944c828fbf0cb00be43e2f08e4ddbad8511f9e9 | CC BY 2.0 | Jan-Helge69 | Washing time. | https://farm3.staticflickr.com/3799/19147650445_bbf6a8cec1_o.jpg |
| 6d2f02eb1436c483 | caa477adaf33e7665dc4baa595851b3f47227686b8122fed8e40f4607485bf5d | CC BY 2.0 | Mark Skrobola | South Sea Whale Fishing I | https://farm4.staticflickr.com/207/479159891_a3208ebdca_o.jpg |
| 000595fe6fee6369 | c1bc6365249a8e1bc71202c2f992237a687797c786103c7be9617f1692a941b8 | CC BY 2.0 | Donald Lee Pardue | Frozen Holly | https://c2.staticflickr.com/9/8089/8416776003_9f2636ca56_o.jpg |
| 004545770f4770c7 | 55e6d9d254873e004a1b915ca52bf017ff8fdfc2dcd962fb37ba5f1cf753e166 | CC BY 2.0 | marissa anderson | upload | https://farm8.staticflickr.com/8675/16436063561_c4e3338fda_o.jpg |
| 6d3faa1def65659c | b1bf777f3b484aa639a20487466c29ff29b6c2aad025ea3fc12c0cf7546445ad | CC BY 2.0 | gniliep | Ruta del Modernisme | https://c5.staticflickr.com/2/1149/1388423408_01c623efc7_o.jpg |
| 6aff04e9c32aec0f | b5aaaca18c2a38fa950bfdc1e730eedd44d701be984ce3503d4e96f0447f694c | CC BY 2.0 | Umbrela Verde | Din aceasta masina nu se arunca gunoi pe strada | https://c8.staticflickr.com/4/3204/2920783325_52f18f12a6_o.jpg |
| 6d39cc5647c50169 | c3884b2c6b794cc433a19179c757574c62159f98a62e34047dcd9fe290eccd7b | CC BY 2.0 | Katherine Tompkins | Mercedes SLS AMG 02 | https://c2.staticflickr.com/6/5288/5355136583_309cb30d35_o.jpg |
| 000c4d66ce89aa69 | 21369ff0f3936dd0f4624cd389be0c03a3f969a9db27b2ec4d750de24ce66c87 | CC BY 2.0 | Floriana | zoe mangia la neve | https://c2.staticflickr.com/4/3113/3197300261_c9a0d7ee93_o.jpg |
| 6d3a72a10e460bab | fbd65782e483fcd5ca94ea046da90c0437e1e1e559c82664ddad0f93b7c68918 | CC BY 2.0 | slgckgc | Bullpen | https://c4.staticflickr.com/5/4031/4694599312_6a85b50791_o.jpg |
| 6d46d43a5a85ade4 | 9a12308219d778c4292d1593a56e5b994cec986fec38649007bf45112f2e97fd | CC BY 2.0 | Paul Reynolds | Hello | https://farm5.staticflickr.com/26/103369862_5fcdb2ffb2_o.jpg |
| 6b113b3edbadfe5d | 36d8884adbf0ad9a9482e961ff98c3f079e44fc8e46ff772d4b6032bd2cffd51 | CC BY 2.0 | picdrops | Fiat 500 | https://c6.staticflickr.com/1/2/2807682_bc54023ee2_o.jpg |
| 6d42b325aeaae75b | 5af1d674758c45e797d57449c6d2163f83bbb2aa295df24169b3f8648bd97cc8 | CC BY 2.0 | Edna Winti | Sticky Geraniums | https://c4.staticflickr.com/1/431/18919086269_88f3fb2356_o.jpg |
| 15c7889ea09afffc | e320221a51c1d1ba13818ea20c478e8dffe31262eb8b63bb231d654e82ed66fe | CC BY 2.0 | U.S. Army Environmental Command | Polk electric vehicles | https://c5.staticflickr.com/3/2003/3546003478_8e625022c3_o.jpg |
| 68fd84cdcea3a551 | 98b10b86a215b5df4aca6ed0b090dd40cb1e42706a77d4894ccd5769adc49284 | CC BY 2.0 | muffinn | TRNC - North Cyprus - Oleander ? | https://farm2.staticflickr.com/7634/16229916634_52f23ec66b_o.jpg |
| 76a378a08464d3e5 | f2bee1efe304fe949a69bf2a5607b5ff73d72dee4bbc928e2e62f8c96b613c55 | CC BY 2.0 | ShashiBellamkonda | Aloo Bonda at the Vindalho Restaurant in Portland OR | https://farm6.staticflickr.com/4035/4629274930_bec7eb5c76_o.jpg |
| 00bdb008eb688497 | ab92d7f05b62b6467ce7000b28ed72698c582108f8a3a763d6f52b5aa3cfb1ee | CC BY 2.0 | Brandon Morse | macy | https://farm8.staticflickr.com/3/3174018_d585a9e70d_o.jpg |
| 6d4d3c1d00d05d44 | 84f61ce6128c490ab83b7f09e2997f841be7cd8eb079a62b501a18f1981cbee8 | CC BY 2.0 | Rinaldo Wurglitsch | Flowers, Burgenland | https://farm5.staticflickr.com/2239/2071318539_e1418e1566_o.jpg |
| 15cf8b68219cc950 | 66abe9f6ddee4bebd8136aa994c9f0612c224a98efc3164dd39835dac5e639bf | CC BY 2.0 | SteelCityHobbies | MRR_0106 | https://farm1.staticflickr.com/3152/2915202823_02793269d0_o.jpg |
| 690fc066a6a3d493 | e2c6c11766387c65b5b2522972a2b5328f4590d828c0c00ce654735b3c870792 | CC BY 2.0 | Jose Luis Cernadas Iglesias | 4216-Austin Healey 3000. | https://farm4.staticflickr.com/8631/15770711593_6b74b62788_o.jpg |
| 76b0217d4e53252f | 2fb0857180351b7ecab9bb7862061bd7c59d8890f94d9a572aa306c64d1c0346 | CC BY 2.0 | Declan Keegan | Vietnam Pair | https://c8.staticflickr.com/4/3674/9637629799_7f4ce7ea3d_o.jpg |
| 6d507443740be438 | b681aeb9e2faa09e7301b60180504d5ed085805196d06b21e5fac5d250c25098 | CC BY 2.0 | Andreas März | Amphitheater Pula 20110914-20110914-IMG_7288_89_90_Lr_ShiftN_Lr | https://c1.staticflickr.com/7/6116/6222573640_db84dcc070_o.jpg |
| 00230c216711fceb | 9f3d70d0cb7052c3a25eb6b37df19ebcee4226c9a66cfee3a6bd479db3580bbb | CC BY 2.0 | 陳 清 | Ruf BTR | https://c4.staticflickr.com/1/44/144429519_9567ff4044_o.jpg |
| 0069e8be6d4f66f0 | 15a05f435d14cc0480feec106799e95ab1d7e5595d6e0bc13f0ab2ebd99bfc30 | CC BY 2.0 | Cristiano Betta | Pizza | https://farm1.staticflickr.com/3314/3453989964_ee0e5ba84c_o.jpg |
| 00cfb039bd7f1eaf | 010da41156df1ecdf5c0a89f6f9bf80f4c43c1c5abfb1fca5f190e603b89471a | CC BY 2.0 | Maria Keays | Moss flowers | https://c8.staticflickr.com/6/5068/5585722333_93b8298a28_o.jpg |
| 76bbfc4674d69782 | a169f3be69d802394ab045ce48b364776ca7ff7b532dcea2d8880532e222d7b6 | CC BY 2.0 | Steve Moses | Northfield Flood | https://farm3.staticflickr.com/4111/5029381372_9875c37143_o.jpg |
| 6d63ff2e7a348052 | 08003f625fb1b21ab2fed13dff774e23659a11ee7651b9ff8c10fce608460b4c | CC BY 2.0 | FRANCISCO JOSE GARCIA | Mar-y-PECES | https://farm3.staticflickr.com/5316/5876557065_cd82561786_o.jpg |
| 002f8241bd829022 | ff98eb319e886f808d6b823f013ea4ced9bf790142304fb8b09aa9c0e26c654f | CC BY 2.0 | Joel Dueck | Aug02_005 | https://farm3.staticflickr.com/1038/987060274_102e7b91b3_o.jpg |
| 001a794d1865ee47 | ef108c37f010f2864eaa4b1935533d88dd5d183cd7f2677a0728d3b3fee62c46 | CC BY 2.0 | Jonny White | Racing Green | https://farm8.staticflickr.com/5010/5336089950_606e26141f_o.jpg |
| 6d7e62303248672c | ccc14201197482b9a18725f68e57a2a1b63771b0058ef4865482defb0ebe83ac | CC BY 2.0 | Charlie Cowins | Morning Roses | https://c5.staticflickr.com/3/2192/2459393614_86c21f0689_o.jpg |
| 6b392cc009c6d4d4 | cb0befcde081420ee5ff63a3205d80178f5afaedf73950ac1ff1c1f101b9401b | CC BY 2.0 | Ivan Granger | Lost Tennis Ball | https://farm5.staticflickr.com/3018/2675881526_d18781c408_o.jpg |
| 6d721fd74e08fdd1 | dc749d8221a74402cc85ddf7f6a2f55edb01208f92e3fe435bcebbdb0a971b01 | CC BY 2.0 | Ryan Vaarsi | New Neighborhood 41 | https://farm2.staticflickr.com/7029/6396472631_353d438e71_o.jpg |
| 0035a4bfeda1b637 | 12e39383c7f5b64cb43b77f31e9e50af980309bc7b48e33db3cdd358a742fc1b | CC BY 2.0 | A M | 481779_310015055764971_83399097_n | https://farm8.staticflickr.com/8221/8266725786_25b93f5b46_o.jpg |
| 6d72a6035393f7e2 | ff1f76d6dfa1d838861e508effc8bd27263a84ccb810fe249b3b088704c4deaa | CC BY 2.0 | Canine To Five | DSCF3182 | https://farm3.staticflickr.com/8716/16260686844_a57f208c22_o.jpg |
| 6d869506f1d70b60 | 04b2f5cdb368093b4dcec99994c1bb8faf5e98a0f57a90a0f71d7671a47a73fa | CC BY 2.0 | Lissa M. Cowan | lemon pickle | https://farm1.staticflickr.com/3865/14389214908_6006cab69b_o.jpg |
| 6b4405d3c536cd95 | 0fd56514c85da67f2e57f40cf8d72c4845d189e6bb55a59d60b0892949c66bc9 | CC BY 2.0 | Matt Mylan | What's your favorite #SUV trim level? | https://farm6.staticflickr.com/376/19132055723_2d2a85e00a_o.jpg |
| 6d7fd62bcf91f8ce | 0de72f3313818cf7c94d8532a74d062b75ac191d2cda168ee593cea0a4bd02ca | CC BY 2.0 | Tomasz Stasiuk | CS Stargate 3 | https://c7.staticflickr.com/4/3126/2625421491_8a56d86275_o.jpg |
| 15fab63c26dd0012 | 04ea17c027d81b22d6cd9e706a8c5ecc87058569dae813d8a57abb5d363731d0 | CC BY 2.0 | Angelin Song | young kitten | https://farm3.staticflickr.com/2875/8885888537_03c8b8d92e_o.jpg |
| 692ce98ac3f52a6b | 9a6653479c9ac410bc956f78913da9be631a6198e58e1933329c6f8c4a9dd148 | CC BY 2.0 | Mike Avila | Hot Fudge Sundae | https://c4.staticflickr.com/6/5463/6954273924_d2c08195e2_o.jpg |
| 76d8919159c2a5c5 | 9a173443a2e2fcf93ec919236edaa10b8113f2e36353deb2601575c6e03f0e36 | CC BY 2.0 | iTopic | Mighty Mouse (4) | https://farm6.staticflickr.com/2439/3580966273_6b40581381_o.jpg |
| 00f2a6588b75b6ac | 5693e414c12f1b878fa3133588ef67db384a1fa41ef112d070367c7b40013071 | CC BY 2.0 | Claudia_midori | P.J. Clarke´s | https://c5.staticflickr.com/4/3015/3094619348_44ab7b3823_o.jpg |
| 6d8f5ffce5290289 | 721b44e12dcbc36be24292d3f12eafc1e5a52079d1e3ec71664d2184670d00b5 | CC BY 2.0 | Piutus | CIMG3379 | https://c2.staticflickr.com/3/2382/2223723867_2333c96689_o.jpg |
| 1601c8627c7a6dce | a8f5cc6294844acbf3d540e2b024c57a27bc0e580478305660e8aaca420773a6 | CC BY 2.0 | smalljude | macaron morning! | https://c7.staticflickr.com/6/5259/5532460295_0cb5b2229c_o.jpg |
| 6936613e8950503b | c647ddc5ac661dc93f6e2967c5961a3054227d774e1df42e4f8b157bb08cf46d | CC BY 2.0 | Sonny Abesamis | Sashimi Special | https://c4.staticflickr.com/6/5825/21268416398_c632e1b6dc_o.jpg |
| 76df750979327a6e | e4425ae7a22a36605b14a0347c893232551b8166ee5a9cc975e3ab5f37aee145 | CC BY 2.0 | jimbomack66 | Border Collie (Smooth Coat) - &quot;Sweety&quot; | https://c7.staticflickr.com/4/3614/3670970534_a490e44b1f_o.jpg |
| 6d9fbc51a1948a40 | a9c3c56b49ce10600e9707f684966bdfd10d0b49bd1d9e956e60c6f763f55fe1 | CC BY 2.0 | Simone Smith | Fried Chicken and French Fries | https://farm1.staticflickr.com/8477/8206812051_5b8055d308_o.jpg |
| 004a30a1ca460088 | 926dd7882e0473eca98ff302fe2ac8e36dfdb89b465d8b5b1f6ace5de0a44ed7 | CC BY 2.0 | Polska Zielona Sieć | Ostatni dzwonek dla Klimatu | https://c1.staticflickr.com/3/2568/3730497876_fbe9ef5ecd_o.jpg |
| 009ed9b2c12b097b | 317a7f59d542a09b8aa66985effa0850d0db214180c86c58507ee2c69d1d0ca1 | CC BY 2.0 | Anthony Agius | Pfandautomat | https://c4.staticflickr.com/9/8811/16675183824_c982b78ce6_o.jpg |
| 010267b65baaf1bd | 4d1d49ac73b8af649cc1d7b6a6e222f9bed6857b425ccfa274855948f7ec32c5 | CC BY 2.0 | ttarasiuk | DSCN1278 | https://c6.staticflickr.com/5/4081/4915981753_8097bed9b4_o.jpg |
| 76e56ef75fc48252 | 1a63396d210a53282e1818f2d0c82f201f7dc59916c8645ed8d3002dcce787de | CC BY 2.0 | Aapo Haapanen | Untitled | https://farm3.staticflickr.com/50/134875243_b1d1fc25b3_o.jpg |
| 6daa5fd5b62325ed | ebe43b0c770ce20c8cea4015da08e2c8c57ce28805432656461122ee8b3021f4 | CC BY 2.0 | E. Dronkert | Zenuwenplasje | https://c6.staticflickr.com/6/5185/5640902658_5070b86e5f_o.jpg |
| 0052ea56ee869426 | 1f5d107f7835cc31082c4c5046f5aad55d4667f1bf9e82ca0c7d0d0db1460cc7 | CC BY 2.0 | Will Folsom | The Elusive Eight | https://farm7.staticflickr.com/4046/5127727938_61207669d2_o.jpg |
| 0040009ad56c2bc2 | 1ed9ec78e7f562611db672eae1ee7f4a824d4a19fd9580eb63295301063b4c90 | CC BY 2.0 | Emma | Red-floral-pixie-bag | https://farm3.staticflickr.com/5174/5405309020_7ce65b0636_o.jpg |
| 6dbf3dc50ed63189 | ad5a871096032c6df9e30f1902e06c2f52edc0a4fa1ac6d2f3764ee3fb71855b | CC BY 2.0 | uosɐɾ ɹnɥʇɹɐɔɯ | Grated Cheese | https://c2.staticflickr.com/4/3586/3620577189_2e33ea5b4c_o.jpg |
| 6b736f399900710c | 1e7d8fe2850508ecc0f0424638a7c260a4d23dd706f364a4a4f93271f3b0f249 | CC BY 2.0 | judywitts | upload | https://c5.staticflickr.com/9/8624/16182226523_7082099950_o.jpg |
| 6db778b3a22b2f75 | 1c0caf0cca176e03e14a383b2efeda2b11bb46ecda6e729a7921e688e63725e4 | CC BY 2.0 | TANAKA Juuyoh (田中十洋) | Primrose / Primula / 桜草(サクラソウ) | https://farm6.staticflickr.com/3140/2721508722_97b276d24b_o.jpg |
| 0060dfb7f9a468b5 | 2787a691cc902738e05c18fee73272b571ad37c63f4f29725cb94aba3501fce4 | CC BY 2.0 | ML Spooky | Spooky | https://farm6.staticflickr.com/78/208259954_f2827b1e22_o.jpg |
| 6db95897c0862708 | 0cf87e8a45af7b549b782246fd0251f995a24787751af8862a14e6758a54d24e | CC BY 2.0 | Mark Surman | Xmas 2010 in Whistler | https://c1.staticflickr.com/6/5043/5293959342_d7ff09e414_o.jpg |
| 6dc4ffdc568cabf7 | 20bb9cb5a3df4c04fc5b1016b133407326a41e86e44a82cb9c6c2582ade73276 | CC BY 2.0 | airwaves1 | DSCN0191 | https://farm8.staticflickr.com/7098/7379671294_9b0ede6ccb_o.jpg |
| 6b7ddda09fe4e3c4 | e023d95f2f7f7637d65c72385044b9f06fdb07825b8ca92a84bf59031cd163b6 | CC BY 2.0 | GPS 56 | Looking for food | https://farm5.staticflickr.com/3679/11041344266_7b8ecfa95b_o.jpg |
| 6dc173851ab41373 | 1ce8b1ceaaf891093730a734cecee07427f73f595b4d6a420d0eb65e6b66ef46 | CC BY 2.0 | NOAA&#x27;s National Ocean Service | Container Ship | https://farm4.staticflickr.com/5126/5369581593_df746deeff_o.jpg |
