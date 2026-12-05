# ССЫЛКА НА ДАТАСЕТ https://disk.yandex.ru/d/WzaBBl5j3X0tpw

# Источники и авторство — 2 500 фотографий

Архив `fruits_next_2500_yolo.zip`. В [`sources.csv`](sources.csv) для каждого изображения указаны файл в архиве, ссылка на оригинал или набор данных, автор, сведения о лицензии и происхождение разметки. Номера фотографий и имена файлов позволяют найти запись для конкретного кадра.

## Источники

| Набор | Фото | Авторство | Лицензия и происхождение рамок |
|---|---:|---|---|
| [Duhok-FruitVeg16 (DFV16)](https://zenodo.org/records/22783222) | 604 | Batool Abdulsatar Abdulghani | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Исходные рамки приведены к классам и структуре этой подборки. |
| [Orange Fruit and Peduncle RGB-D Image Dataset](https://zenodo.org/records/23199294) | 320 | Alaeddin Bani Milhim, Diego Mauricio Freire Bastidas, Andrei Catalan | [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). Рамки получены из исходных масок видимой части плода. |
| [Dataset of Banana Prata Catarina Images Labeled in Eight Ripeness Stages](https://data.mendeley.com/datasets/7vb4djkbrc/1) | 300 | José Luciano, João Pedro Holanda Neves, Marcus Vinicius, Emannuel Diego Gonçalves de Freitas, Danielo G. Gomes | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Рамки исходного COCO-приложения переведены в YOLO HBB. |
| [Annotated FruitNet and FruitBox](https://www.kaggle.com/datasets/mirlab/annotated-fruitnet-and-fruitbox) | 280 | Kailas Patil, Vishal Meshram (photographs), Misaj Sharafudeen, Vinod Chandra S. S. (annotations) | Фото [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) по [FruitNet](https://data.mendeley.com/datasets/b6fftwbr2v/2). Условия для рамок не подтверждены. Исходные фото из FruitNet. Рамки из Annotated FruitNet преобразованы в классы подборки. |
| [BananaID](https://data.mendeley.com/datasets/h6n5srjjyw/1) | 207 | Siti Mutrofin, Chastine Fatichah, Anny Yuniarti, Eko Setiawan | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Рамки добавлены при сборке по выделенному контуру одиночных бананов. |
| [Fruit Object Detection](https://www.kaggle.com/datasets/gtekx9/fruit-object-detection) | 195 | eunpyohong (source release), gtekx9 (prepared release) | [MIT](https://opensource.org/license/mit) по карточке выпуска, права на исходные фото не подтверждены. Исходные рамки переведены в YOLO HBB. |
| [DiaMOS Plant](https://zenodo.org/records/5557313) | 185 | Gianni Fenu, Francesca Maridina Malloci | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Исходные рамки сопоставлены с классом груши. |
| [COCO 2017 / Flickr](https://cocodataset.org/dataset/termsofuse.htm) | 117 | Авторы фото указаны по данным Flickr, где они доступны. Исходная разметка © COCO Consortium. | Лицензии фото приведены построчно. Исходная разметка [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Часть рамок на бананах уточнена при сборке. |
| [PFruitlet640](https://www.kaggle.com/datasets/projectlzp201910094/pfruitlet640) | 115 | Sergejs Kodors, Marks Sondors, Ilmars Apeinans, Imants Zarembo, Gunars Lacis, Edgars Rubauskis, Kristine Karklina | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Исходные рамки сопоставлены с классом груши. |
| [KFuji RGB-DS](https://zenodo.org/records/3715991) | 105 | Jordi Gené-Mola, Verónica Vilaplana, Joan R. Rosell-Polo, Josep-Ramon Morros, Javier Ruiz-Hidalgo, Eduard Gregorio | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Рамки COCO переведены в YOLO HBB. |
| [Berremangra Orange](https://zenodo.org/records/20481328) | 58 | Caner Beldek, Zoe Cobbler, Emre Sariyildiz, Gursel Alici, Son Lam Phung | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Рамки получены из исходных масок видимой части плода. |
| [Fruits Dataset (Apples, Carrots, Oranges)](https://huggingface.co/datasets/johnatanvq/fruits-dataset) | 14 | Johnatan VQ (dataset publisher) | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Исходные рамки Label Studio сопоставлены с классами подборки. |

## Подготовка подборки

При сборке отобраны и проверены на повторы фотографии, сформированы `train`, `val` и `test`, файлы переименованы и сохранены в JPG. Разметка приведена к формату YOLO HBB. Для части снимков рамки получены из масок или добавлены заново. Точное происхождение рамок по кадрам указано в `sources.csv`.

## Перед публикацией

- В группе COCO / Flickr у 73 фото указано ограничение NC. У 25 фото в манифесте есть ID оригинала Flickr, а имя автора нужно уточнить по ссылке. Лицензии фотографий проверяются по отдельным снимкам.
- Для 244 файлов разметки Annotated FruitNet условия повторного распространения не подтверждены. Лицензия на оригинальные фотографии FruitNet указана отдельно.
- Для Fruit Object Detection указана лицензия выпуска. Право на распространение оригинальных фотографий нужно подтвердить по их первоисточникам.

Для отдельных материалов действуют условия соответствующего источника. Лицензии и уведомления об авторстве следует сохранять при передаче подборки. Для материалов с условием ShareAlike учитывайте его при распространении адаптаций.
