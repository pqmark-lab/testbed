**E1 per algorithm**

**ML-KEM-512** — keypair / encaps / decaps / decaps_invalid; median cycles, ms at the board's measured clock, × = median / pqm4 `m4fspeed` on the L4R5ZI; stack in bytes (mode is comparable with pqm4, max is for sizing); flash = scheme + FIPS202 bytes

| board | lib | impl | Keccak | cycles | ms | × pqm4 m4fspeed | stack_mode | stack_max | flash | qualified |
| --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --- |
| L4R5ZI (M4) | mlkem_native | c | C, same permutation, stack ctx | 670,726 / 769,758 / 964,674 / 964,674 | 33.5 / 38.5 / 48.2 / 48.2 | – / – / – / – | 9,440 / 12,080 / 12,840 / 12,840 | 9,544 / 12,184 / 12,944 / 12,944 | 8,160 + 7,684 | yes |
| L4R5ZI (M4) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 780,250 / 874,412 / 1,071,732 / 1,071,732 | 39.0 / 43.7 / 53.6 / 53.6 | – / – / – / – | 6,180 / 8,812 / 9,588 / 9,588 | 6,272 / 8,904 / 9,680 / 9,680 | 4,668 + 7,932 | yes |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | asm (pqm4) | 559,266 / 661,446 / 836,702 / 836,706 | 27.9 / 33.1 / 41.8 / 41.8 | – / – / – / – | 6,152 / 8,784 / 9,560 / 9,560 | 6,224 / 8,784 / 9,632 / 9,632 | 4,668 + 9,848 | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 564,813 / 561,472 / 717,182 / 717,181 | 28.2 / 28.1 / 35.8 / 35.8 | – / – / – / – | 776 / 816 / 824 / 824 | 880 / 920 / 928 / 928 | – | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 693,408 / 716,546 / 926,327 / 926,326 | 34.6 / 35.8 / 46.3 / 46.3 | – / – / – / – | 832 / 872 / 880 / 880 | 936 / 976 / 984 / 984 | – | yes |
| L552ZE-Q (M33) | mlkem_native | c | C, same permutation, stack ctx | 613,746 / 713,654 / 894,574 / 894,528 | 30.7 / 35.6 / 44.7 / 44.7 | – / – / – / – | 9,440 / 12,080 / 12,840 / 12,840 | 9,544 / 12,184 / 12,944 / 12,944 | 8,236 + 7,656 | yes |
| L552ZE-Q (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 711,487 / 820,548 / 1,008,000 / 1,008,064 | 35.5 / 41.0 / 50.3 / 50.3 | – / – / – / – | 6,188 / 8,820 / 9,588 / 9,588 | 6,280 / 8,912 / 9,680 / 9,680 | 4,700 + 7,928 | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 501,603 / 506,218 / 653,140 / 653,026 | 25.0 / 25.3 / 32.6 / 32.6 | – / – / – / – | 776 / 816 / 816 / 816 | 880 / 920 / 920 / 920 | – | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 644,855 / 672,582 / 872,964 / 872,865 | 32.2 / 33.6 / 43.6 / 43.5 | – / – / – / – | 832 / 872 / 872 / 872 | 936 / 976 / 976 / 976 | – | yes |
| L552ZE-Q #2 (M33) | mlkem_native | c | C, same permutation, stack ctx | 613,746 / 713,654 / 894,574 / 894,528 | 30.7 / 35.7 / 44.7 / 44.7 | – / – / – / – | 9,440 / 12,080 / 12,840 / 12,840 | 9,544 / 12,184 / 12,944 / 12,944 | 8,236 + 7,656 | yes |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 711,487 / 820,548 / 1,008,000 / 1,008,064 | 35.6 / 41.0 / 50.4 / 50.4 | – / – / – / – | 6,188 / 8,820 / 9,588 / 9,588 | 6,280 / 8,912 / 9,680 / 9,680 | 4,700 + 7,928 | yes |
| Pico 2 (M33) | mlkem_native | c | C, same permutation, stack ctx | 611,302 / 711,185 / 891,428 / 891,432 | 30.6 / 35.6 / 44.6 / 44.6 | – / – / – / – | 9,440 / 12,080 / 12,840 / 12,840 | 9,544 / 12,184 / 12,944 / 12,944 | 8,236 + 7,656 | yes |
| Pico 2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 708,755 / 817,940 / 1,006,492 / 1,006,490 | 35.4 / 40.9 / 50.3 / 50.3 | – / – / – / – | 6,188 / 8,820 / 9,588 / 9,588 | 6,280 / 8,912 / 9,680 / 9,680 | 4,700 + 7,928 | yes |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | asm (pqm4) | 599,169 / 712,587 / 880,197 / 880,197 | 30.0 / 35.6 / 44.0 / 44.0 | – / – / – / – | 6,160 / 8,792 / 9,560 / 9,560 | 6,232 / 8,864 / 9,632 / 9,632 | 4,700 + 9,860 | yes |
| Pico 2 (Hazard3) | mlkem_native | c | C, same permutation, stack ctx | 633,960 / 717,378 / 899,910 / 899,910 | 31.7 / 35.9 / 45.0 / 45.0 | – / – / – / – | 9,424 / 12,080 / 12,816 / 12,816 | 9,424 / 12,080 / 12,816 / 12,816 | 9,628 + 8,472 | yes |
| Pico 2 (Hazard3) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 759,714 / 866,780 / 1,061,386 / 1,061,386 | 38.0 / 43.3 / 53.1 / 53.1 | – / – / – / – | 6,292 / 8,916 / 9,700 / 9,700 | 6,312 / 8,916 / 9,700 / 9,700 | 5,478 + 8,336 | yes |

**ML-KEM-768** — keypair / encaps / decaps / decaps_invalid; median cycles, ms at the board's measured clock, × = median / pqm4 `m4fspeed` on the L4R5ZI; stack in bytes (mode is comparable with pqm4, max is for sizing); flash = scheme + FIPS202 bytes

| board | lib | impl | Keccak | cycles | ms | × pqm4 m4fspeed | stack_mode | stack_max | flash | qualified |
| --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --- |
| L4R5ZI (M4) | libcrux | libcrux | C (libcrux_sha3, generated) | 3,121,580 / 3,704,906 / 4,648,224 / 4,648,222 | 156.0 / 185.1 / 232.3 / 232.3 | – / – / – / – | 51,216 / 51,128 / 50,624 / 50,624 | 51,320 / 51,128 / 50,624 / 50,680 | – | yes |
| L4R5ZI (M4) | libcrux | libcrux_os | C (libcrux_sha3, generated) | 3,538,019 / 4,278,823 / 5,390,184 / 5,390,168 | 176.8 / 213.8 / 269.3 / 269.3 | – / – / – / – | 47,256 / 48,128 / 47,112 / 47,112 | 47,360 / 48,184 / 47,168 / 47,112 | – | yes |
| L4R5ZI (M4) | mlkem_native | c | C, same permutation, stack ctx | 1,103,976 / 1,198,510 / 1,465,676 / 1,465,675 | 55.2 / 59.9 / 73.2 / 73.2 | – / – / – / – | 14,112 / 17,256 / 18,336 / 18,336 | 14,216 / 17,360 / 18,440 / 18,440 | 8,328 + 7,576 | yes |
| L4R5ZI (M4) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 1,277,004 / 1,431,425 / 1,694,322 / 1,694,320 | 63.8 / 71.5 / 84.7 / 84.7 | – / – / – / – | 10,276 / 13,412 / 14,508 / 14,508 | 10,368 / 13,504 / 14,616 / 14,600 | 4,688 + 7,932 | yes |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | asm (pqm4) | 926,458 / 1,072,415 / 1,304,592 / 1,304,593 | 46.3 / 53.6 / 65.2 / 65.2 | – / – / – / – | 10,248 / 13,384 / 14,480 / 14,480 | 10,320 / 13,456 / 14,552 / 14,552 | 4,688 + 9,848 | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 900,552 / 928,854 / 1,151,738 / 1,151,740 | 45.0 / 46.4 / 57.6 / 57.6 | – / – / – / – | 776 / 816 / 824 / 824 | 880 / 920 / 928 / 928 | – | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 1,121,978 / 1,193,228 / 1,492,919 / 1,492,920 | 56.1 / 59.6 / 74.6 / 74.6 | – / – / – / – | 832 / 872 / 880 / 880 | 936 / 976 / 984 / 984 | – | yes |
| L552ZE-Q (M33) | libcrux | libcrux_os | C (libcrux_sha3, generated) | 3,314,005 / 4,028,202 / 5,086,378 / 5,086,352 | 165.4 / 201.1 / 253.9 / 253.9 | – / – / – / – | 47,256 / 48,128 / 47,112 / 47,112 | 47,312 / 48,232 / 47,112 / 47,216 | – | yes |
| L552ZE-Q (M33) | mlkem_native | c | C, same permutation, stack ctx | 1,001,887 / 1,105,030 / 1,351,901 / 1,351,816 | 50.0 / 55.2 / 67.5 / 67.5 | – / – / – / – | 14,112 / 17,256 / 18,336 / 18,336 | 14,216 / 17,360 / 18,440 / 18,440 | 8,388 + 7,568 | yes |
| L552ZE-Q (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 1,169,762 / 1,342,258 / 1,589,888 / 1,589,932 | 58.4 / 67.0 / 79.4 / 79.4 | – / – / – / – | 10,284 / 13,420 / 14,508 / 14,508 | 10,376 / 13,512 / 14,600 / 14,600 | 4,712 + 7,928 | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 796,900 / 830,342 / 1,038,361 / 1,038,250 | 39.8 / 41.4 / 51.8 / 51.8 | – / – / – / – | 776 / 816 / 816 / 816 | 880 / 920 / 920 / 920 | – | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 1,042,499 / 1,115,776 / 1,399,947 / 1,399,850 | 52.0 / 55.7 / 69.8 / 69.8 | – / – / – / – | 832 / 872 / 872 / 872 | 936 / 976 / 976 / 976 | – | yes |
| L552ZE-Q #2 (M33) | mlkem_native | c | C, same permutation, stack ctx | 1,001,887 / 1,105,030 / 1,351,901 / 1,351,816 | 50.1 / 55.2 / 67.6 / 67.6 | – / – / – / – | 14,112 / 17,256 / 18,336 / 18,336 | 14,216 / 17,360 / 18,440 / 18,440 | 8,388 + 7,568 | yes |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 1,169,762 / 1,342,258 / 1,589,888 / 1,589,932 | 58.5 / 67.1 / 79.5 / 79.5 | – / – / – / – | 10,284 / 13,420 / 14,508 / 14,508 | 10,376 / 13,512 / 14,600 / 14,600 | 4,712 + 7,928 | yes |
| Pico 2 (M33) | mlkem_native | c | C, same permutation, stack ctx | 997,390 / 1,100,754 / 1,346,500 / 1,346,502 | 49.9 / 55.0 / 67.3 / 67.3 | – / – / – / – | 14,112 / 17,256 / 18,336 / 18,336 | 14,216 / 17,360 / 18,440 / 18,440 | 8,388 + 7,568 | yes |
| Pico 2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 1,165,515 / 1,337,901 / 1,587,252 / 1,587,250 | 58.3 / 66.9 / 79.4 / 79.4 | – / – / – / – | 10,284 / 13,420 / 14,508 / 14,508 | 10,376 / 13,512 / 14,600 / 14,600 | 4,712 + 7,928 | yes |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | asm (pqm4) | 994,182 / 1,162,246 / 1,382,140 / 1,382,141 | 49.7 / 58.1 / 69.1 / 69.1 | – / – / – / – | 10,256 / 13,392 / 14,480 / 14,480 | 10,328 / 13,464 / 14,552 / 14,552 | 4,712 + 9,860 | yes |
| Pico 2 (Hazard3) | mlkem_native | c | C, same permutation, stack ctx | 1,046,491 / 1,122,083 / 1,373,745 / 1,373,745 | 52.3 / 56.1 / 68.7 / 68.7 | – / – / – / – | 14,096 / 17,232 / 18,288 / 18,288 | 14,096 / 17,232 / 18,288 / 18,288 | 10,112 + 8,196 | yes |
| Pico 2 (Hazard3) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 1,251,124 / 1,418,440 / 1,674,738 / 1,674,738 | 62.6 / 70.9 / 83.7 / 83.7 | – / – / – / – | 10,372 / 13,508 / 14,612 / 14,612 | 10,372 / 13,508 / 14,612 / 14,612 | 5,486 + 8,336 | yes |

**ML-KEM-1024** — keypair / encaps / decaps / decaps_invalid; median cycles, ms at the board's measured clock, × = median / pqm4 `m4fspeed` on the L4R5ZI; stack in bytes (mode is comparable with pqm4, max is for sizing); flash = scheme + FIPS202 bytes

| board | lib | impl | Keccak | cycles | ms | × pqm4 m4fspeed | stack_mode | stack_max | flash | qualified |
| --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --- |
| L4R5ZI (M4) | libcrux | libcrux | C (libcrux_sha3, generated) | 4,969,727 / 5,545,365 / 6,709,711 / 6,709,694 | 248.3 / 277.1 / 335.3 / 335.3 | – / – / – / – | 73,360 / 75,408 / 74,008 / 74,008 | 73,464 / 75,448 / 74,008 / 74,112 | – | yes |
| L4R5ZI (M4) | libcrux | libcrux_os | C (libcrux_sha3, generated) | 5,508,355 / 6,377,347 / 7,764,918 / 7,764,930 | 275.2 / 318.7 / 388.0 / 388.0 | – / – / – / – | 68,280 / 71,560 / 69,592 / 69,592 | 68,384 / 71,632 / 69,592 / 69,592 | – | yes |
| L4R5ZI (M4) | mlkem_native | c | C, same permutation, stack ctx | 1,655,278 / 1,780,510 / 2,132,168 / 2,132,154 | 82.7 / 89.0 / 106.5 / 106.5 | – / – / – / – | 19,168 / 22,824 / 24,384 / 24,384 | 19,272 / 22,928 / 24,488 / 24,488 | 8,732 + 7,280 | yes |
| L4R5ZI (M4) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 2,005,693 / 2,182,248 / 2,515,369 / 2,515,374 | 100.2 / 109.0 / 125.7 / 125.7 | – / – / – / – | 15,296 / 18,848 / 20,424 / 20,424 | 15,400 / 18,952 / 20,528 / 20,528 | 5,400 + 7,932 | yes |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | asm (pqm4) | 1,444,185 / 1,612,256 / 1,901,891 / 1,901,894 | 72.2 / 80.6 / 95.0 / 95.0 | – / – / – / – | 15,128 / 18,776 / 20,352 / 20,352 | 15,232 / 18,880 / 20,456 / 20,456 | 5,400 + 9,848 | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 1,415,709 / 1,451,331 / 1,740,776 / 1,740,773 | 70.7 / 72.5 / 87.0 / 87.0 | – / – / – / – | 776 / 816 / 824 / 824 | 880 / 920 / 928 / 928 | – | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 1,763,707 / 1,852,741 / 2,241,726 / 2,241,722 | 88.1 / 92.6 / 112.0 / 112.0 | – / – / – / – | 832 / 872 / 880 / 880 | 936 / 976 / 984 / 984 | – | yes |
| L552ZE-Q (M33) | libcrux | libcrux_os | C (libcrux_sha3, generated) | 5,164,544 / 6,021,498 / 7,336,233 / 7,336,232 | 257.8 / 300.6 / 366.2 / 366.2 | – / – / – / – | 68,280 / 71,560 / 69,592 / 69,592 | 68,280 / 71,560 / 69,696 / 69,592 | – | yes |
| L552ZE-Q (M33) | mlkem_native | c | C, same permutation, stack ctx | 1,507,896 / 1,645,993 / 1,962,130 / 1,962,090 | 75.3 / 82.2 / 98.0 / 98.0 | – / – / – / – | 19,168 / 22,832 / 24,392 / 24,392 | 19,272 / 22,936 / 24,496 / 24,496 | 8,768 + 7,252 | yes |
| L552ZE-Q (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 1,841,554 / 2,044,315 / 2,356,292 / 2,356,320 | 92.0 / 102.1 / 117.7 / 117.7 | – / – / – / – | 15,288 / 18,848 / 20,416 / 20,416 | 15,304 / 18,880 / 20,520 / 20,520 | 5,396 + 7,928 | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 1,246,684 / 1,286,446 / 1,555,289 / 1,555,177 | 62.2 / 64.2 / 77.6 / 77.6 | – / – / – / – | 776 / 816 / 816 / 816 | 880 / 816 / 920 / 816 | – | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 1,637,474 / 1,726,514 / 2,094,174 / 2,094,080 | 81.7 / 86.1 / 104.5 / 104.5 | – / – / – / – | 832 / 872 / 872 / 872 | 832 / 976 / 976 / 976 | – | yes |
| L552ZE-Q #2 (M33) | mlkem_native | c | C, same permutation, stack ctx | 1,507,896 / 1,645,993 / 1,962,130 / 1,962,090 | 75.4 / 82.3 / 98.1 / 98.1 | – / – / – / – | 19,168 / 22,832 / 24,392 / 24,392 | 19,272 / 22,936 / 24,496 / 24,496 | 8,768 + 7,252 | yes |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 1,841,554 / 2,044,315 / 2,356,292 / 2,356,320 | 92.1 / 102.2 / 117.8 / 117.8 | – / – / – / – | 15,288 / 18,848 / 20,416 / 20,416 | 15,304 / 18,880 / 20,520 / 20,520 | 5,396 + 7,928 | yes |
| Pico 2 (M33) | mlkem_native | c | C, same permutation, stack ctx | 1,502,288 / 1,640,790 / 1,955,768 / 1,955,771 | 75.1 / 82.0 / 97.8 / 97.8 | – / – / – / – | 19,168 / 22,832 / 24,392 / 24,392 | 19,272 / 22,936 / 24,496 / 24,496 | 8,768 + 7,252 | yes |
| Pico 2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 1,835,060 / 2,037,381 / 2,351,756 / 2,351,744 | 91.8 / 101.9 / 117.6 / 117.6 | – / – / – / – | 15,288 / 18,848 / 20,416 / 20,416 | 15,304 / 18,952 / 20,520 / 20,520 | 5,396 + 7,928 | yes |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | asm (pqm4) | 1,561,785 / 1,759,781 / 2,032,649 / 2,032,650 | 78.1 / 88.0 / 101.6 / 101.6 | – / – / – / – | 15,128 / 18,776 / 20,344 / 20,344 | 15,232 / 18,880 / 20,448 / 20,448 | 5,396 + 9,860 | yes |
| Pico 2 (Hazard3) | mlkem_native | c | C, same permutation, stack ctx | 1,571,558 / 1,681,104 / 2,009,236 / 2,009,236 | 78.6 / 84.1 / 100.5 / 100.5 | – / – / – / – | 19,152 / 22,800 / 24,336 / 24,336 | 19,152 / 22,800 / 24,336 / 24,336 | 10,494 + 7,796 | yes |
| Pico 2 (Hazard3) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 1,960,406 / 2,156,012 / 2,480,946 / 2,480,946 | 98.0 / 107.8 / 124.1 / 124.1 | – / – / – / – | 15,248 / 18,848 / 20,432 / 20,432 | 15,248 / 18,848 / 20,432 / 20,432 | 6,704 + 8,336 | yes |

**ML-DSA-44** — keypair / sign / verify; median cycles, ms at the board's measured clock, × = median / pqm4 `m4f` on the L4R5ZI; stack in bytes (mode is comparable with pqm4, max is for sizing); flash = scheme + FIPS202 bytes

| board | lib | impl | Keccak | cycles | ms | × pqm4 m4f | stack_mode | stack_max | flash | qualified |
| --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --- |
| L4R5ZI (M4) | mldsa_native | c | C, same permutation, stack ctx | 2,443,456 / 6,058,001 / 2,481,884 | 122.1 / 302.7 / 124.0 | – / – / – | 28,016 / 49,792 / 30,040 | 28,120 / 49,896 / 30,144 | 14,236 + 6,844 | yes |
| L4R5ZI (M4) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 2,909,977 / 7,641,044 / 3,027,506 | 145.4 / 381.8 / 151.3 | – / – / – | 38,320 / 51,824 / 36,016 | 38,424 / 51,928 / 36,120 | 8,032 + 7,932 | yes |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | asm (pqm4) | 1,757,402 / 5,758,820 / 1,921,788 | 87.8 / 287.7 / 96.0 | – / – / – | 38,304 / 52,008 / 36,200 | 38,408 / 52,112 / 36,304 | 8,060 + 9,848 | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 2,092,788 / 4,403,673 / 2,056,618 | 104.6 / 220.1 / 102.8 | – / – / – | 616 / 824 / 696 | 720 / 928 / 792 | – | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 2,412,706 / 4,899,912 / 2,352,566 | 120.6 / 244.8 / 117.6 | – / – / – | 672 / 880 / 752 | 776 / 984 / 856 | – | yes |
| L552ZE-Q (M33) | mldsa_native | c | C, same permutation, stack ctx | 2,233,079 / 5,823,820 / 2,280,824 | 111.5 / 290.8 / 113.9 | – / – / – | 28,016 / 49,792 / 30,040 | 28,120 / 49,896 / 30,144 | 14,312 + 6,824 | yes |
| L552ZE-Q (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 2,602,660 / 6,814,696 / 2,688,169 | 130.0 / 340.3 / 134.2 | – / – / – | 38,320 / 51,824 / 36,016 | 38,424 / 51,928 / 36,120 | 8,096 + 7,928 | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 1,822,396 / 4,059,268 / 1,818,350 | 90.9 / 202.5 / 90.7 | – / – / – | 616 / 824 / 688 | 720 / 928 / 776 | – | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 2,208,154 / 4,657,180 / 2,175,091 | 110.2 / 232.4 / 108.5 | – / – / – | 672 / 880 / 744 | 776 / 984 / 848 | – | yes |
| L552ZE-Q #2 (M33) | mldsa_native | c | C, same permutation, stack ctx | 2,233,079 / 5,823,820 / 2,280,824 | 111.6 / 291.1 / 114.0 | – / – / – | 28,016 / 49,792 / 30,040 | 28,120 / 49,896 / 30,144 | 14,312 + 6,824 | yes |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 2,602,660 / 6,814,696 / 2,688,169 | 130.1 / 340.7 / 134.4 | – / – / – | 38,320 / 51,824 / 36,016 | 38,424 / 51,928 / 36,120 | 8,096 + 7,928 | yes |
| Pico 2 (M33) | mldsa_native | c | C, same permutation, stack ctx | 2,223,746 / 5,800,326 / 2,271,727 | 111.2 / 290.0 / 113.6 | – / – / – | 28,016 / 49,792 / 30,040 | 28,120 / 49,896 / 30,144 | 14,312 + 6,824 | yes |
| Pico 2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 2,599,767 / 6,805,798 / 2,685,282 | 130.0 / 340.3 / 134.3 | – / – / – | 38,320 / 51,824 / 36,016 | 38,424 / 51,928 / 36,120 | 8,096 + 7,928 | yes |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | asm (pqm4) | 1,912,251 / 5,666,682 / 2,024,046 | 95.6 / 283.3 / 101.2 | – / – / – | 38,304 / 52,008 / 36,200 | 38,408 / 52,112 / 36,304 | 8,116 + 9,860 | yes |
| Pico 2 (Hazard3) | mldsa_native | c | C, same permutation, stack ctx | 2,489,275 / 7,074,403 / 2,597,680 | 124.5 / 353.7 / 129.9 | – / – / – | 28,064 / 49,776 / 30,016 | 28,064 / 49,776 / 30,016 | 17,356 + 7,222 | yes |
| Pico 2 (Hazard3) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 2,870,190 / 8,376,689 / 3,051,680 | 143.5 / 418.9 / 152.6 | – / – / – | 38,304 / 51,792 / 36,016 | 38,304 / 51,792 / 36,016 | 10,096 + 8,336 | yes |

**ML-DSA-65** — keypair / sign / verify; median cycles, ms at the board's measured clock, × = median / pqm4 `m4f` on the L4R5ZI; stack in bytes (mode is comparable with pqm4, max is for sizing); flash = scheme + FIPS202 bytes

| board | lib | impl | Keccak | cycles | ms | × pqm4 m4f | stack_mode | stack_max | flash | qualified |
| --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --- |
| L4R5ZI (M4) | mldsa_native | c | C, same permutation, stack ctx | 4,219,260 / 9,796,907 / 4,136,520 | 210.8 / 489.5 / 206.7 | – / – / – | 43,392 / 73,376 / 45,440 | 43,496 / 73,480 / 45,544 | 14,836 + 6,844 | yes |
| L4R5ZI (M4) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 5,126,901 / 12,931,063 / 5,110,638 | 256.2 / 646.1 / 255.4 | – / – / – | 60,848 / 79,472 / 57,552 | 60,952 / 79,576 / 57,656 | 7,628 + 7,932 | yes |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | asm (pqm4) | 3,015,614 / 9,704,944 / 3,158,294 | 150.7 / 484.9 / 157.8 | – / – / – | 60,832 / 79,656 / 57,736 | 60,936 / 79,760 / 57,840 | 7,648 + 9,848 | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 3,614,594 / 7,121,653 / 3,495,208 | 180.6 / 355.9 / 174.7 | – / – / – | 616 / 824 / 696 | 720 / 928 / 792 | – | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 4,176,682 / 7,970,666 / 4,015,368 | 208.7 / 398.3 / 200.6 | – / – / – | 672 / 880 / 752 | 776 / 984 / 848 | – | yes |
| L552ZE-Q (M33) | mldsa_native | c | C, same permutation, stack ctx | 3,835,378 / 9,251,447 / 3,800,982 | 191.5 / 462.0 / 189.8 | – / – / – | 43,384 / 73,368 / 45,432 | 43,488 / 73,472 / 45,536 | 15,016 + 6,824 | yes |
| L552ZE-Q (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 4,584,021 / 11,548,247 / 4,542,263 | 228.9 / 576.7 / 226.8 | – / – / – | 60,848 / 79,472 / 57,552 | 60,952 / 79,576 / 57,656 | 7,664 + 7,928 | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 3,137,581 / 6,487,023 / 3,064,212 | 156.5 / 323.6 / 152.9 | – / – / – | 616 / 824 / 688 | 720 / 928 / 776 | – | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 3,815,532 / 7,510,704 / 3,691,494 | 190.4 / 374.7 / 184.2 | – / – / – | 672 / 880 / 744 | 776 / 984 / 832 | – | yes |
| L552ZE-Q #2 (M33) | mldsa_native | c | C, same permutation, stack ctx | 3,835,378 / 9,251,447 / 3,800,982 | 191.7 / 462.5 / 190.0 | – / – / – | 43,384 / 73,368 / 45,432 | 43,488 / 73,472 / 45,536 | 15,016 + 6,824 | yes |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 4,584,021 / 11,548,247 / 4,542,263 | 229.2 / 577.3 / 227.1 | – / – / – | 60,848 / 79,472 / 57,552 | 60,952 / 79,576 / 57,656 | 7,664 + 7,928 | yes |
| Pico 2 (M33) | mldsa_native | c | C, same permutation, stack ctx | 3,817,422 / 9,211,694 / 3,785,726 | 190.9 / 460.6 / 189.3 | – / – / – | 43,384 / 73,368 / 45,432 | 43,488 / 73,472 / 45,536 | 15,016 + 6,824 | yes |
| Pico 2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 4,580,148 / 11,539,224 / 4,538,604 | 229.0 / 577.0 / 226.9 | – / – / – | 60,848 / 79,472 / 57,552 | 60,952 / 79,576 / 57,656 | 7,664 + 7,928 | yes |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | asm (pqm4) | 3,318,736 / 9,588,571 / 3,370,569 | 165.9 / 479.4 / 168.5 | – / – / – | 60,832 / 79,656 / 57,736 | 60,936 / 79,760 / 57,840 | 7,676 + 9,860 | yes |
| Pico 2 (Hazard3) | mldsa_native | c | C, same permutation, stack ctx | 4,259,629 / 11,205,870 / 4,305,179 | 213.0 / 560.3 / 215.3 | – / – / – | 43,440 / 73,344 / 45,392 | 43,440 / 73,344 / 45,392 | 18,468 + 7,222 | yes |
| Pico 2 (Hazard3) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 5,029,637 / 14,241,250 / 5,098,745 | 251.5 / 712.1 / 254.9 | – / – / – | 60,848 / 79,456 / 57,568 | 60,848 / 79,456 / 57,568 | 9,842 + 8,336 | yes |

**ML-DSA-87** — keypair / sign / verify; median cycles, ms at the board's measured clock, × = median / pqm4 `m4f` on the L4R5ZI; stack in bytes (mode is comparable with pqm4, max is for sizing); flash = scheme + FIPS202 bytes

| board | lib | impl | Keccak | cycles | ms | × pqm4 m4f | stack_mode | stack_max | flash | qualified |
| --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --- |
| L4R5ZI (M4) | mldsa_native | c | C, same permutation, stack ctx | 7,208,432 / 13,169,272 / 7,108,822 | 360.2 / 658.0 / 355.2 | – / – / – | 72,080 / 112,560 / 74,384 | 72,184 / 112,664 / 74,488 | 14,752 + 6,844 | yes |
| L4R5ZI (M4) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 8,696,915 / 16,904,636 / 8,772,880 | 434.6 / 844.7 / 438.4 | – / – / – | 97,712 / 122,480 / 92,656 | 97,816 / 122,584 / 92,760 | 7,904 + 7,932 | yes |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | asm (pqm4) | 5,032,455 / 12,148,188 / 5,260,558 | 251.5 / 607.0 / 262.9 | – / – / – | 97,696 / 122,664 / 92,840 | 97,800 / 122,768 / 92,944 | 7,916 + 9,848 | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 6,212,434 / 9,818,447 / 6,060,348 | 310.4 / 490.6 / 302.8 | – / – / – | 616 / 824 / 696 | 720 / 928 / 800 | – | yes |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 7,202,096 / 11,065,074 / 6,990,058 | 359.9 / 552.9 / 349.3 | – / – / – | 672 / 880 / 752 | 776 / 984 / 856 | – | yes |
| L552ZE-Q (M33) | mldsa_native | c | C, same permutation, stack ctx | 6,541,762 / 12,382,748 / 6,469,223 | 326.7 / 618.4 / 323.1 | – / – / – | 72,072 / 112,560 / 74,384 | 72,176 / 112,664 / 74,488 | 14,796 + 6,824 | yes |
| L552ZE-Q (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 7,785,448 / 15,094,305 / 7,809,811 | 388.8 / 753.8 / 390.0 | – / – / – | 97,712 / 122,480 / 92,656 | 97,816 / 122,584 / 92,760 | 7,936 + 7,928 | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | Thumb-2 asm (wolfSSL) | 5,369,876 / 8,839,690 / 5,278,914 | 267.9 / 441.0 / 263.4 | – / – / – | 616 / 824 / 688 | 720 / 928 / 776 | – | yes |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | C (wolfSSL sha3.c) | 6,563,820 / 10,342,967 / 6,400,297 | 327.5 / 516.0 / 319.3 | – / – / – | 672 / 880 / 744 | 776 / 984 / 832 | – | yes |
| L552ZE-Q #2 (M33) | mldsa_native | c | C, same permutation, stack ctx | 6,541,762 / 12,382,748 / 6,469,223 | 327.0 / 619.0 / 323.4 | – / – / – | 72,072 / 112,560 / 74,384 | 72,176 / 112,664 / 74,488 | 14,796 + 6,824 | yes |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 7,785,448 / 15,094,305 / 7,809,811 | 389.2 / 754.6 / 390.4 | – / – / – | 97,712 / 122,480 / 92,656 | 97,816 / 122,584 / 92,760 | 7,936 + 7,928 | yes |
| Pico 2 (M33) | mldsa_native | c | C, same permutation, stack ctx | 6,510,684 / 12,326,628 / 6,442,268 | 325.5 / 616.3 / 322.1 | – / – / – | 72,072 / 112,560 / 74,384 | 72,176 / 112,664 / 74,488 | 14,796 + 6,824 | yes |
| Pico 2 (M33) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 7,779,864 / 15,083,920 / 7,804,717 | 389.0 / 754.2 / 390.2 | – / – / – | 97,712 / 122,480 / 92,656 | 97,816 / 122,584 / 92,760 | 7,936 + 7,928 | yes |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | asm (pqm4) | 5,584,616 / 12,210,134 / 5,699,124 | 279.2 / 610.5 / 285.0 | – / – / – | 97,696 / 122,664 / 92,840 | 97,800 / 122,768 / 92,944 | 7,944 + 9,860 | yes |
| Pico 2 (Hazard3) | mldsa_native | c | C, same permutation, stack ctx | 7,196,588 / 14,685,433 / 7,239,228 | 359.8 / 734.3 / 362.0 | – / – / – | 72,112 / 112,528 / 74,352 | 72,112 / 112,528 / 74,352 | 18,006 + 7,222 | yes |
| Pico 2 (Hazard3) | pqclean | pqclean_c | C, malloc'd ctx (PQClean) | 8,485,446 / 18,351,287 / 8,686,761 | 424.3 / 917.6 / 434.4 | – / – / – | 97,712 / 122,464 / 92,688 | 97,712 / 122,464 / 92,688 | 9,974 + 8,336 | yes |

**pqm4 (ours) vs published `benchmarks.md`**

| impl | alg | op | ours mean | published AVG (n) | Δ mean | ours min | published MIN | Δ min | ours median | stack ours / published | within 5% |
| --- | --- | --- | --: | --: | --: | --: | --: | --: | --: | --: | :-: |

Largest |Δ mean|: 0.00%.

**LIB=pqclean vs pqm4 `clean` on the L4R5ZI (same PQClean scheme code)**

| board | impl | alg | op | harness median | pqm4 clean median | Δ median | harness mean | pqm4 clean mean | Δ mean |
| --- | --- | --- | --- | --: | --: | --: | --: | --: | --: |

**Same build across boards: Δ median vs the L4R5ZI (cycles, CLOCK=ref)**

| board | lib | impl | alg | op | median | L4R5ZI median | Δ median | stack_mode Δ (B) |
| --- | --- | --- | --- | --- | --: | --: | --: | --: |
| l552zeq | mlkem_native | c | ML-KEM-512 | keypair | 613,746 | 670,726 | -8.50% | +0 |
| l552zeq | mlkem_native | c | ML-KEM-512 | encaps | 713,654 | 769,758 | -7.29% | +0 |
| l552zeq | mlkem_native | c | ML-KEM-512 | decaps | 894,574 | 964,674 | -7.27% | +0 |
| l552zeq | mlkem_native | c | ML-KEM-512 | decaps_invalid | 894,528 | 964,674 | -7.27% | +0 |
| l552zeq | pqclean | pqclean_c | ML-KEM-512 | keypair | 711,487 | 780,250 | -8.81% | +8 |
| l552zeq | pqclean | pqclean_c | ML-KEM-512 | encaps | 820,548 | 874,412 | -6.16% | +8 |
| l552zeq | pqclean | pqclean_c | ML-KEM-512 | decaps | 1,008,000 | 1,071,732 | -5.95% | +0 |
| l552zeq | pqclean | pqclean_c | ML-KEM-512 | decaps_invalid | 1,008,064 | 1,071,732 | -5.94% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | keypair | 501,603 | 564,813 | -11.19% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | encaps | 506,218 | 561,472 | -9.84% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | decaps | 653,140 | 717,182 | -8.93% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | decaps_invalid | 653,026 | 717,181 | -8.95% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | keypair | 644,855 | 693,408 | -7.00% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | encaps | 672,582 | 716,546 | -6.14% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | decaps | 872,964 | 926,327 | -5.76% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | decaps_invalid | 872,865 | 926,326 | -5.77% | -8 |
| l552zeq_b | mlkem_native | c | ML-KEM-512 | keypair | 613,746 | 670,726 | -8.50% | +0 |
| l552zeq_b | mlkem_native | c | ML-KEM-512 | encaps | 713,654 | 769,758 | -7.29% | +0 |
| l552zeq_b | mlkem_native | c | ML-KEM-512 | decaps | 894,574 | 964,674 | -7.27% | +0 |
| l552zeq_b | mlkem_native | c | ML-KEM-512 | decaps_invalid | 894,528 | 964,674 | -7.27% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-512 | keypair | 711,487 | 780,250 | -8.81% | +8 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-512 | encaps | 820,548 | 874,412 | -6.16% | +8 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-512 | decaps | 1,008,000 | 1,071,732 | -5.95% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-512 | decaps_invalid | 1,008,064 | 1,071,732 | -5.94% | +0 |
| pico2 | mlkem_native | c | ML-KEM-512 | keypair | 611,302 | 670,726 | -8.86% | +0 |
| pico2 | mlkem_native | c | ML-KEM-512 | encaps | 711,185 | 769,758 | -7.61% | +0 |
| pico2 | mlkem_native | c | ML-KEM-512 | decaps | 891,428 | 964,674 | -7.59% | +0 |
| pico2 | mlkem_native | c | ML-KEM-512 | decaps_invalid | 891,432 | 964,674 | -7.59% | +0 |
| pico2 | pqclean | pqclean_c | ML-KEM-512 | keypair | 708,755 | 780,250 | -9.16% | +8 |
| pico2 | pqclean | pqclean_c | ML-KEM-512 | encaps | 817,940 | 874,412 | -6.46% | +8 |
| pico2 | pqclean | pqclean_c | ML-KEM-512 | decaps | 1,006,492 | 1,071,732 | -6.09% | +0 |
| pico2 | pqclean | pqclean_c | ML-KEM-512 | decaps_invalid | 1,006,490 | 1,071,732 | -6.09% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-512 | keypair | 599,169 | 559,266 | +7.13% | +8 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-512 | encaps | 712,587 | 661,446 | +7.73% | +8 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-512 | decaps | 880,197 | 836,702 | +5.20% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-512 | decaps_invalid | 880,197 | 836,706 | +5.20% | +0 |
| pico2_rv | mlkem_native | c | ML-KEM-512 | keypair | 633,960 | 670,726 | -5.48% | -16 |
| pico2_rv | mlkem_native | c | ML-KEM-512 | encaps | 717,378 | 769,758 | -6.80% | +0 |
| pico2_rv | mlkem_native | c | ML-KEM-512 | decaps | 899,910 | 964,674 | -6.71% | -24 |
| pico2_rv | mlkem_native | c | ML-KEM-512 | decaps_invalid | 899,910 | 964,674 | -6.71% | -24 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-512 | keypair | 759,714 | 780,250 | -2.63% | +112 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-512 | encaps | 866,780 | 874,412 | -0.87% | +104 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-512 | decaps | 1,061,386 | 1,071,732 | -0.97% | +112 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-512 | decaps_invalid | 1,061,386 | 1,071,732 | -0.97% | +112 |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | keypair | 3,314,005 | 3,538,019 | -6.33% | +0 |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | encaps | 4,028,202 | 4,278,823 | -5.86% | +0 |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | decaps | 5,086,378 | 5,390,184 | -5.64% | +0 |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | decaps_invalid | 5,086,352 | 5,390,168 | -5.64% | +0 |
| l552zeq | mlkem_native | c | ML-KEM-768 | keypair | 1,001,887 | 1,103,976 | -9.25% | +0 |
| l552zeq | mlkem_native | c | ML-KEM-768 | encaps | 1,105,030 | 1,198,510 | -7.80% | +0 |
| l552zeq | mlkem_native | c | ML-KEM-768 | decaps | 1,351,901 | 1,465,676 | -7.76% | +0 |
| l552zeq | mlkem_native | c | ML-KEM-768 | decaps_invalid | 1,351,816 | 1,465,675 | -7.77% | +0 |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | keypair | 1,169,762 | 1,277,004 | -8.40% | +8 |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | encaps | 1,342,258 | 1,431,425 | -6.23% | +8 |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | decaps | 1,589,888 | 1,694,322 | -6.16% | +0 |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 1,589,932 | 1,694,320 | -6.16% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | keypair | 796,900 | 900,552 | -11.51% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | encaps | 830,342 | 928,854 | -10.61% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | decaps | 1,038,361 | 1,151,738 | -9.84% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | decaps_invalid | 1,038,250 | 1,151,740 | -9.85% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | keypair | 1,042,499 | 1,121,978 | -7.08% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | encaps | 1,115,776 | 1,193,228 | -6.49% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | decaps | 1,399,947 | 1,492,919 | -6.23% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | decaps_invalid | 1,399,850 | 1,492,920 | -6.23% | -8 |
| l552zeq_b | mlkem_native | c | ML-KEM-768 | keypair | 1,001,887 | 1,103,976 | -9.25% | +0 |
| l552zeq_b | mlkem_native | c | ML-KEM-768 | encaps | 1,105,030 | 1,198,510 | -7.80% | +0 |
| l552zeq_b | mlkem_native | c | ML-KEM-768 | decaps | 1,351,901 | 1,465,676 | -7.76% | +0 |
| l552zeq_b | mlkem_native | c | ML-KEM-768 | decaps_invalid | 1,351,816 | 1,465,675 | -7.77% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-768 | keypair | 1,169,762 | 1,277,004 | -8.40% | +8 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-768 | encaps | 1,342,258 | 1,431,425 | -6.23% | +8 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-768 | decaps | 1,589,888 | 1,694,322 | -6.16% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 1,589,932 | 1,694,320 | -6.16% | +0 |
| pico2 | mlkem_native | c | ML-KEM-768 | keypair | 997,390 | 1,103,976 | -9.65% | +0 |
| pico2 | mlkem_native | c | ML-KEM-768 | encaps | 1,100,754 | 1,198,510 | -8.16% | +0 |
| pico2 | mlkem_native | c | ML-KEM-768 | decaps | 1,346,500 | 1,465,676 | -8.13% | +0 |
| pico2 | mlkem_native | c | ML-KEM-768 | decaps_invalid | 1,346,502 | 1,465,675 | -8.13% | +0 |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | keypair | 1,165,515 | 1,277,004 | -8.73% | +8 |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | encaps | 1,337,901 | 1,431,425 | -6.53% | +8 |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | decaps | 1,587,252 | 1,694,322 | -6.32% | +0 |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 1,587,250 | 1,694,320 | -6.32% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-768 | keypair | 994,182 | 926,458 | +7.31% | +8 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-768 | encaps | 1,162,246 | 1,072,415 | +8.38% | +8 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-768 | decaps | 1,382,140 | 1,304,592 | +5.94% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-768 | decaps_invalid | 1,382,141 | 1,304,593 | +5.94% | +0 |
| pico2_rv | mlkem_native | c | ML-KEM-768 | keypair | 1,046,491 | 1,103,976 | -5.21% | -16 |
| pico2_rv | mlkem_native | c | ML-KEM-768 | encaps | 1,122,083 | 1,198,510 | -6.38% | -24 |
| pico2_rv | mlkem_native | c | ML-KEM-768 | decaps | 1,373,745 | 1,465,676 | -6.27% | -48 |
| pico2_rv | mlkem_native | c | ML-KEM-768 | decaps_invalid | 1,373,745 | 1,465,675 | -6.27% | -48 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-768 | keypair | 1,251,124 | 1,277,004 | -2.03% | +96 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-768 | encaps | 1,418,440 | 1,431,425 | -0.91% | +96 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-768 | decaps | 1,674,738 | 1,694,322 | -1.16% | +104 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 1,674,738 | 1,694,320 | -1.16% | +104 |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | keypair | 5,164,544 | 5,508,355 | -6.24% | +0 |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | encaps | 6,021,498 | 6,377,347 | -5.58% | +0 |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | decaps | 7,336,233 | 7,764,918 | -5.52% | +0 |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | decaps_invalid | 7,336,232 | 7,764,930 | -5.52% | +0 |
| l552zeq | mlkem_native | c | ML-KEM-1024 | keypair | 1,507,896 | 1,655,278 | -8.90% | +0 |
| l552zeq | mlkem_native | c | ML-KEM-1024 | encaps | 1,645,993 | 1,780,510 | -7.55% | +8 |
| l552zeq | mlkem_native | c | ML-KEM-1024 | decaps | 1,962,130 | 2,132,168 | -7.97% | +8 |
| l552zeq | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 1,962,090 | 2,132,154 | -7.98% | +8 |
| l552zeq | pqclean | pqclean_c | ML-KEM-1024 | keypair | 1,841,554 | 2,005,693 | -8.18% | -8 |
| l552zeq | pqclean | pqclean_c | ML-KEM-1024 | encaps | 2,044,315 | 2,182,248 | -6.32% | +0 |
| l552zeq | pqclean | pqclean_c | ML-KEM-1024 | decaps | 2,356,292 | 2,515,369 | -6.32% | -8 |
| l552zeq | pqclean | pqclean_c | ML-KEM-1024 | decaps_invalid | 2,356,320 | 2,515,374 | -6.32% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | keypair | 1,246,684 | 1,415,709 | -11.94% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | encaps | 1,286,446 | 1,451,331 | -11.36% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | decaps | 1,555,289 | 1,740,776 | -10.66% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | decaps_invalid | 1,555,177 | 1,740,773 | -10.66% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | keypair | 1,637,474 | 1,763,707 | -7.16% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | encaps | 1,726,514 | 1,852,741 | -6.81% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | decaps | 2,094,174 | 2,241,726 | -6.58% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | decaps_invalid | 2,094,080 | 2,241,722 | -6.59% | -8 |
| l552zeq_b | mlkem_native | c | ML-KEM-1024 | keypair | 1,507,896 | 1,655,278 | -8.90% | +0 |
| l552zeq_b | mlkem_native | c | ML-KEM-1024 | encaps | 1,645,993 | 1,780,510 | -7.55% | +8 |
| l552zeq_b | mlkem_native | c | ML-KEM-1024 | decaps | 1,962,130 | 2,132,168 | -7.97% | +8 |
| l552zeq_b | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 1,962,090 | 2,132,154 | -7.98% | +8 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-1024 | keypair | 1,841,554 | 2,005,693 | -8.18% | -8 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-1024 | encaps | 2,044,315 | 2,182,248 | -6.32% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-1024 | decaps | 2,356,292 | 2,515,369 | -6.32% | -8 |
| l552zeq_b | pqclean | pqclean_c | ML-KEM-1024 | decaps_invalid | 2,356,320 | 2,515,374 | -6.32% | -8 |
| pico2 | mlkem_native | c | ML-KEM-1024 | keypair | 1,502,288 | 1,655,278 | -9.24% | +0 |
| pico2 | mlkem_native | c | ML-KEM-1024 | encaps | 1,640,790 | 1,780,510 | -7.85% | +8 |
| pico2 | mlkem_native | c | ML-KEM-1024 | decaps | 1,955,768 | 2,132,168 | -8.27% | +8 |
| pico2 | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 1,955,771 | 2,132,154 | -8.27% | +8 |
| pico2 | pqclean | pqclean_c | ML-KEM-1024 | keypair | 1,835,060 | 2,005,693 | -8.51% | -8 |
| pico2 | pqclean | pqclean_c | ML-KEM-1024 | encaps | 2,037,381 | 2,182,248 | -6.64% | +0 |
| pico2 | pqclean | pqclean_c | ML-KEM-1024 | decaps | 2,351,756 | 2,515,369 | -6.50% | -8 |
| pico2 | pqclean | pqclean_c | ML-KEM-1024 | decaps_invalid | 2,351,744 | 2,515,374 | -6.51% | -8 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-1024 | keypair | 1,561,785 | 1,444,185 | +8.14% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-1024 | encaps | 1,759,781 | 1,612,256 | +9.15% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-1024 | decaps | 2,032,649 | 1,901,891 | +6.88% | -8 |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-1024 | decaps_invalid | 2,032,650 | 1,901,894 | +6.88% | -8 |
| pico2_rv | mlkem_native | c | ML-KEM-1024 | keypair | 1,571,558 | 1,655,278 | -5.06% | -16 |
| pico2_rv | mlkem_native | c | ML-KEM-1024 | encaps | 1,681,104 | 1,780,510 | -5.58% | -24 |
| pico2_rv | mlkem_native | c | ML-KEM-1024 | decaps | 2,009,236 | 2,132,168 | -5.77% | -48 |
| pico2_rv | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 2,009,236 | 2,132,154 | -5.76% | -48 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-1024 | keypair | 1,960,406 | 2,005,693 | -2.26% | -48 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-1024 | encaps | 2,156,012 | 2,182,248 | -1.20% | +0 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-1024 | decaps | 2,480,946 | 2,515,369 | -1.37% | +8 |
| pico2_rv | pqclean | pqclean_c | ML-KEM-1024 | decaps_invalid | 2,480,946 | 2,515,374 | -1.37% | +8 |
| l552zeq | mldsa_native | c | ML-DSA-44 | keypair | 2,233,079 | 2,443,456 | -8.61% | +0 |
| l552zeq | mldsa_native | c | ML-DSA-44 | sign | 5,823,820 | 6,058,001 | -3.87% | +0 |
| l552zeq | mldsa_native | c | ML-DSA-44 | verify | 2,280,824 | 2,481,884 | -8.10% | +0 |
| l552zeq | mldsa_native | c | ML-DSA-44 | sign_mu | 5,806,467 | 6,038,802 | -3.85% | +0 |
| l552zeq | pqclean | pqclean_c | ML-DSA-44 | keypair | 2,602,660 | 2,909,977 | -10.56% | +0 |
| l552zeq | pqclean | pqclean_c | ML-DSA-44 | sign | 6,814,696 | 7,641,044 | -10.81% | +0 |
| l552zeq | pqclean | pqclean_c | ML-DSA-44 | verify | 2,688,169 | 3,027,506 | -11.21% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | keypair | 1,822,396 | 2,092,788 | -12.92% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign | 4,059,268 | 4,403,673 | -7.82% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | verify | 1,818,350 | 2,056,618 | -11.59% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign_mu | 4,043,827 | 4,385,932 | -7.80% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | keypair | 2,208,154 | 2,412,706 | -8.48% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign | 4,657,180 | 4,899,912 | -4.95% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | verify | 2,175,091 | 2,352,566 | -7.54% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign_mu | 4,638,221 | 4,879,166 | -4.94% | -8 |
| l552zeq_b | mldsa_native | c | ML-DSA-44 | keypair | 2,233,079 | 2,443,456 | -8.61% | +0 |
| l552zeq_b | mldsa_native | c | ML-DSA-44 | sign | 5,823,820 | 6,058,001 | -3.87% | +0 |
| l552zeq_b | mldsa_native | c | ML-DSA-44 | verify | 2,280,824 | 2,481,884 | -8.10% | +0 |
| l552zeq_b | mldsa_native | c | ML-DSA-44 | sign_mu | 5,806,467 | 6,038,802 | -3.85% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-44 | keypair | 2,602,660 | 2,909,977 | -10.56% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-44 | sign | 6,814,696 | 7,641,044 | -10.81% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-44 | verify | 2,688,169 | 3,027,506 | -11.21% | +0 |
| pico2 | mldsa_native | c | ML-DSA-44 | keypair | 2,223,746 | 2,443,456 | -8.99% | +0 |
| pico2 | mldsa_native | c | ML-DSA-44 | sign | 5,800,326 | 6,058,001 | -4.25% | +0 |
| pico2 | mldsa_native | c | ML-DSA-44 | verify | 2,271,727 | 2,481,884 | -8.47% | +0 |
| pico2 | mldsa_native | c | ML-DSA-44 | sign_mu | 5,783,212 | 6,038,802 | -4.23% | +0 |
| pico2 | pqclean | pqclean_c | ML-DSA-44 | keypair | 2,599,767 | 2,909,977 | -10.66% | +0 |
| pico2 | pqclean | pqclean_c | ML-DSA-44 | sign | 6,805,798 | 7,641,044 | -10.93% | +0 |
| pico2 | pqclean | pqclean_c | ML-DSA-44 | verify | 2,685,282 | 3,027,506 | -11.30% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-44 | keypair | 1,912,251 | 1,757,402 | +8.81% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-44 | sign | 5,666,682 | 5,758,820 | -1.60% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-44 | verify | 2,024,046 | 1,921,788 | +5.32% | +0 |
| pico2_rv | mldsa_native | c | ML-DSA-44 | keypair | 2,489,275 | 2,443,456 | +1.88% | +48 |
| pico2_rv | mldsa_native | c | ML-DSA-44 | sign | 7,074,403 | 6,058,001 | +16.78% | -16 |
| pico2_rv | mldsa_native | c | ML-DSA-44 | verify | 2,597,680 | 2,481,884 | +4.67% | -24 |
| pico2_rv | mldsa_native | c | ML-DSA-44 | sign_mu | 7,055,918 | 6,038,802 | +16.84% | -24 |
| pico2_rv | pqclean | pqclean_c | ML-DSA-44 | keypair | 2,870,190 | 2,909,977 | -1.37% | -16 |
| pico2_rv | pqclean | pqclean_c | ML-DSA-44 | sign | 8,376,689 | 7,641,044 | +9.63% | -32 |
| pico2_rv | pqclean | pqclean_c | ML-DSA-44 | verify | 3,051,680 | 3,027,506 | +0.80% | +0 |
| l552zeq | mldsa_native | c | ML-DSA-65 | keypair | 3,835,378 | 4,219,260 | -9.10% | -8 |
| l552zeq | mldsa_native | c | ML-DSA-65 | sign | 9,251,447 | 9,796,907 | -5.57% | -8 |
| l552zeq | mldsa_native | c | ML-DSA-65 | verify | 3,800,982 | 4,136,520 | -8.11% | -8 |
| l552zeq | mldsa_native | c | ML-DSA-65 | sign_mu | 9,234,124 | 9,777,726 | -5.56% | -8 |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | keypair | 4,584,021 | 5,126,901 | -10.59% | +0 |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | sign | 11,548,247 | 12,931,063 | -10.69% | +0 |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | verify | 4,542,263 | 5,110,638 | -11.12% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | keypair | 3,137,581 | 3,614,594 | -13.20% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign | 6,487,023 | 7,121,653 | -8.91% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | verify | 3,064,212 | 3,495,208 | -12.33% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign_mu | 6,471,587 | 7,103,897 | -8.90% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | keypair | 3,815,532 | 4,176,682 | -8.65% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign | 7,510,704 | 7,970,666 | -5.77% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | verify | 3,691,494 | 4,015,368 | -8.07% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign_mu | 7,491,668 | 7,949,922 | -5.76% | -8 |
| l552zeq_b | mldsa_native | c | ML-DSA-65 | keypair | 3,835,378 | 4,219,260 | -9.10% | -8 |
| l552zeq_b | mldsa_native | c | ML-DSA-65 | sign | 9,251,447 | 9,796,907 | -5.57% | -8 |
| l552zeq_b | mldsa_native | c | ML-DSA-65 | verify | 3,800,982 | 4,136,520 | -8.11% | -8 |
| l552zeq_b | mldsa_native | c | ML-DSA-65 | sign_mu | 9,234,124 | 9,777,726 | -5.56% | -8 |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-65 | keypair | 4,584,021 | 5,126,901 | -10.59% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-65 | sign | 11,548,247 | 12,931,063 | -10.69% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-65 | verify | 4,542,263 | 5,110,638 | -11.12% | +0 |
| pico2 | mldsa_native | c | ML-DSA-65 | keypair | 3,817,422 | 4,219,260 | -9.52% | -8 |
| pico2 | mldsa_native | c | ML-DSA-65 | sign | 9,211,694 | 9,796,907 | -5.97% | -8 |
| pico2 | mldsa_native | c | ML-DSA-65 | verify | 3,785,726 | 4,136,520 | -8.48% | -8 |
| pico2 | mldsa_native | c | ML-DSA-65 | sign_mu | 9,194,568 | 9,777,726 | -5.96% | -8 |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | keypair | 4,580,148 | 5,126,901 | -10.66% | +0 |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | sign | 11,539,224 | 12,931,063 | -10.76% | +0 |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | verify | 4,538,604 | 5,110,638 | -11.19% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-65 | keypair | 3,318,736 | 3,015,614 | +10.05% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-65 | sign | 9,588,571 | 9,704,944 | -1.20% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-65 | verify | 3,370,569 | 3,158,294 | +6.72% | +0 |
| pico2_rv | mldsa_native | c | ML-DSA-65 | keypair | 4,259,629 | 4,219,260 | +0.96% | +48 |
| pico2_rv | mldsa_native | c | ML-DSA-65 | sign | 11,205,870 | 9,796,907 | +14.38% | -32 |
| pico2_rv | mldsa_native | c | ML-DSA-65 | verify | 4,305,179 | 4,136,520 | +4.08% | -48 |
| pico2_rv | mldsa_native | c | ML-DSA-65 | sign_mu | 11,187,398 | 9,777,726 | +14.42% | -40 |
| pico2_rv | pqclean | pqclean_c | ML-DSA-65 | keypair | 5,029,637 | 5,126,901 | -1.90% | +0 |
| pico2_rv | pqclean | pqclean_c | ML-DSA-65 | sign | 14,241,250 | 12,931,063 | +10.13% | -16 |
| pico2_rv | pqclean | pqclean_c | ML-DSA-65 | verify | 5,098,745 | 5,110,638 | -0.23% | +16 |
| l552zeq | mldsa_native | c | ML-DSA-87 | keypair | 6,541,762 | 7,208,432 | -9.25% | -8 |
| l552zeq | mldsa_native | c | ML-DSA-87 | sign | 12,382,748 | 13,169,272 | -5.97% | +0 |
| l552zeq | mldsa_native | c | ML-DSA-87 | verify | 6,469,223 | 7,108,822 | -9.00% | +0 |
| l552zeq | mldsa_native | c | ML-DSA-87 | sign_mu | 12,365,468 | 13,150,188 | -5.97% | +0 |
| l552zeq | pqclean | pqclean_c | ML-DSA-87 | keypair | 7,785,448 | 8,696,915 | -10.48% | +0 |
| l552zeq | pqclean | pqclean_c | ML-DSA-87 | sign | 15,094,305 | 16,904,636 | -10.71% | +0 |
| l552zeq | pqclean | pqclean_c | ML-DSA-87 | verify | 7,809,811 | 8,772,880 | -10.98% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | keypair | 5,369,876 | 6,212,434 | -13.56% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign | 8,839,690 | 9,818,447 | -9.97% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | verify | 5,278,914 | 6,060,348 | -12.89% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign_mu | 8,824,222 | 9,800,671 | -9.96% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | keypair | 6,563,820 | 7,202,096 | -8.86% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign | 10,342,967 | 11,065,074 | -6.53% | +0 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | verify | 6,400,297 | 6,990,058 | -8.44% | -8 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign_mu | 10,323,971 | 11,044,333 | -6.52% | -8 |
| l552zeq_b | mldsa_native | c | ML-DSA-87 | keypair | 6,541,762 | 7,208,432 | -9.25% | -8 |
| l552zeq_b | mldsa_native | c | ML-DSA-87 | sign | 12,382,748 | 13,169,272 | -5.97% | +0 |
| l552zeq_b | mldsa_native | c | ML-DSA-87 | verify | 6,469,223 | 7,108,822 | -9.00% | +0 |
| l552zeq_b | mldsa_native | c | ML-DSA-87 | sign_mu | 12,365,468 | 13,150,188 | -5.97% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-87 | keypair | 7,785,448 | 8,696,915 | -10.48% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-87 | sign | 15,094,305 | 16,904,636 | -10.71% | +0 |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-87 | verify | 7,809,811 | 8,772,880 | -10.98% | +0 |
| pico2 | mldsa_native | c | ML-DSA-87 | keypair | 6,510,684 | 7,208,432 | -9.68% | -8 |
| pico2 | mldsa_native | c | ML-DSA-87 | sign | 12,326,628 | 13,169,272 | -6.40% | +0 |
| pico2 | mldsa_native | c | ML-DSA-87 | verify | 6,442,268 | 7,108,822 | -9.38% | +0 |
| pico2 | mldsa_native | c | ML-DSA-87 | sign_mu | 12,309,614 | 13,150,188 | -6.39% | +0 |
| pico2 | pqclean | pqclean_c | ML-DSA-87 | keypair | 7,779,864 | 8,696,915 | -10.54% | +0 |
| pico2 | pqclean | pqclean_c | ML-DSA-87 | sign | 15,083,920 | 16,904,636 | -10.77% | +0 |
| pico2 | pqclean | pqclean_c | ML-DSA-87 | verify | 7,804,717 | 8,772,880 | -11.04% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-87 | keypair | 5,584,616 | 5,032,455 | +10.97% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-87 | sign | 12,210,134 | 12,148,188 | +0.51% | +0 |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-87 | verify | 5,699,124 | 5,260,558 | +8.34% | +0 |
| pico2_rv | mldsa_native | c | ML-DSA-87 | keypair | 7,196,588 | 7,208,432 | -0.16% | +32 |
| pico2_rv | mldsa_native | c | ML-DSA-87 | sign | 14,685,433 | 13,169,272 | +11.51% | -32 |
| pico2_rv | mldsa_native | c | ML-DSA-87 | verify | 7,239,228 | 7,108,822 | +1.83% | -32 |
| pico2_rv | mldsa_native | c | ML-DSA-87 | sign_mu | 14,667,061 | 13,150,188 | +11.53% | -40 |
| pico2_rv | pqclean | pqclean_c | ML-DSA-87 | keypair | 8,485,446 | 8,696,915 | -2.43% | +0 |
| pico2_rv | pqclean | pqclean_c | ML-DSA-87 | sign | 18,351,287 | 16,904,636 | +8.56% | -16 |
| pico2_rv | pqclean | pqclean_c | ML-DSA-87 | verify | 8,686,761 | 8,772,880 | -0.98% | +32 |

**Same core, other library: native c vs pqclean_c, Δ median**

| board | lib | alg | op | native median | pqclean_c median | Δ median |
| --- | --- | --- | --- | --: | --: | --: |
| l4r5zi | mlkem_native | ML-KEM-512 | keypair | 670,726 | 780,250 | -14.04% |
| l4r5zi | mlkem_native | ML-KEM-512 | encaps | 769,758 | 874,412 | -11.97% |
| l4r5zi | mlkem_native | ML-KEM-512 | decaps | 964,674 | 1,071,732 | -9.99% |
| l4r5zi | mlkem_native | ML-KEM-512 | decaps_invalid | 964,674 | 1,071,732 | -9.99% |
| l552zeq | mlkem_native | ML-KEM-512 | keypair | 613,746 | 711,487 | -13.74% |
| l552zeq | mlkem_native | ML-KEM-512 | encaps | 713,654 | 820,548 | -13.03% |
| l552zeq | mlkem_native | ML-KEM-512 | decaps | 894,574 | 1,008,000 | -11.25% |
| l552zeq | mlkem_native | ML-KEM-512 | decaps_invalid | 894,528 | 1,008,064 | -11.26% |
| l552zeq_b | mlkem_native | ML-KEM-512 | keypair | 613,746 | 711,487 | -13.74% |
| l552zeq_b | mlkem_native | ML-KEM-512 | encaps | 713,654 | 820,548 | -13.03% |
| l552zeq_b | mlkem_native | ML-KEM-512 | decaps | 894,574 | 1,008,000 | -11.25% |
| l552zeq_b | mlkem_native | ML-KEM-512 | decaps_invalid | 894,528 | 1,008,064 | -11.26% |
| pico2 | mlkem_native | ML-KEM-512 | keypair | 611,302 | 708,755 | -13.75% |
| pico2 | mlkem_native | ML-KEM-512 | encaps | 711,185 | 817,940 | -13.05% |
| pico2 | mlkem_native | ML-KEM-512 | decaps | 891,428 | 1,006,492 | -11.43% |
| pico2 | mlkem_native | ML-KEM-512 | decaps_invalid | 891,432 | 1,006,490 | -11.43% |
| pico2_rv | mlkem_native | ML-KEM-512 | keypair | 633,960 | 759,714 | -16.55% |
| pico2_rv | mlkem_native | ML-KEM-512 | encaps | 717,378 | 866,780 | -17.24% |
| pico2_rv | mlkem_native | ML-KEM-512 | decaps | 899,910 | 1,061,386 | -15.21% |
| pico2_rv | mlkem_native | ML-KEM-512 | decaps_invalid | 899,910 | 1,061,386 | -15.21% |
| l4r5zi | mlkem_native | ML-KEM-768 | keypair | 1,103,976 | 1,277,004 | -13.55% |
| l4r5zi | mlkem_native | ML-KEM-768 | encaps | 1,198,510 | 1,431,425 | -16.27% |
| l4r5zi | mlkem_native | ML-KEM-768 | decaps | 1,465,676 | 1,694,322 | -13.49% |
| l4r5zi | mlkem_native | ML-KEM-768 | decaps_invalid | 1,465,675 | 1,694,320 | -13.49% |
| l552zeq | mlkem_native | ML-KEM-768 | keypair | 1,001,887 | 1,169,762 | -14.35% |
| l552zeq | mlkem_native | ML-KEM-768 | encaps | 1,105,030 | 1,342,258 | -17.67% |
| l552zeq | mlkem_native | ML-KEM-768 | decaps | 1,351,901 | 1,589,888 | -14.97% |
| l552zeq | mlkem_native | ML-KEM-768 | decaps_invalid | 1,351,816 | 1,589,932 | -14.98% |
| l552zeq_b | mlkem_native | ML-KEM-768 | keypair | 1,001,887 | 1,169,762 | -14.35% |
| l552zeq_b | mlkem_native | ML-KEM-768 | encaps | 1,105,030 | 1,342,258 | -17.67% |
| l552zeq_b | mlkem_native | ML-KEM-768 | decaps | 1,351,901 | 1,589,888 | -14.97% |
| l552zeq_b | mlkem_native | ML-KEM-768 | decaps_invalid | 1,351,816 | 1,589,932 | -14.98% |
| pico2 | mlkem_native | ML-KEM-768 | keypair | 997,390 | 1,165,515 | -14.42% |
| pico2 | mlkem_native | ML-KEM-768 | encaps | 1,100,754 | 1,337,901 | -17.73% |
| pico2 | mlkem_native | ML-KEM-768 | decaps | 1,346,500 | 1,587,252 | -15.17% |
| pico2 | mlkem_native | ML-KEM-768 | decaps_invalid | 1,346,502 | 1,587,250 | -15.17% |
| pico2_rv | mlkem_native | ML-KEM-768 | keypair | 1,046,491 | 1,251,124 | -16.36% |
| pico2_rv | mlkem_native | ML-KEM-768 | encaps | 1,122,083 | 1,418,440 | -20.89% |
| pico2_rv | mlkem_native | ML-KEM-768 | decaps | 1,373,745 | 1,674,738 | -17.97% |
| pico2_rv | mlkem_native | ML-KEM-768 | decaps_invalid | 1,373,745 | 1,674,738 | -17.97% |
| l4r5zi | mlkem_native | ML-KEM-1024 | keypair | 1,655,278 | 2,005,693 | -17.47% |
| l4r5zi | mlkem_native | ML-KEM-1024 | encaps | 1,780,510 | 2,182,248 | -18.41% |
| l4r5zi | mlkem_native | ML-KEM-1024 | decaps | 2,132,168 | 2,515,369 | -15.23% |
| l4r5zi | mlkem_native | ML-KEM-1024 | decaps_invalid | 2,132,154 | 2,515,374 | -15.24% |
| l552zeq | mlkem_native | ML-KEM-1024 | keypair | 1,507,896 | 1,841,554 | -18.12% |
| l552zeq | mlkem_native | ML-KEM-1024 | encaps | 1,645,993 | 2,044,315 | -19.48% |
| l552zeq | mlkem_native | ML-KEM-1024 | decaps | 1,962,130 | 2,356,292 | -16.73% |
| l552zeq | mlkem_native | ML-KEM-1024 | decaps_invalid | 1,962,090 | 2,356,320 | -16.73% |
| l552zeq_b | mlkem_native | ML-KEM-1024 | keypair | 1,507,896 | 1,841,554 | -18.12% |
| l552zeq_b | mlkem_native | ML-KEM-1024 | encaps | 1,645,993 | 2,044,315 | -19.48% |
| l552zeq_b | mlkem_native | ML-KEM-1024 | decaps | 1,962,130 | 2,356,292 | -16.73% |
| l552zeq_b | mlkem_native | ML-KEM-1024 | decaps_invalid | 1,962,090 | 2,356,320 | -16.73% |
| pico2 | mlkem_native | ML-KEM-1024 | keypair | 1,502,288 | 1,835,060 | -18.13% |
| pico2 | mlkem_native | ML-KEM-1024 | encaps | 1,640,790 | 2,037,381 | -19.47% |
| pico2 | mlkem_native | ML-KEM-1024 | decaps | 1,955,768 | 2,351,756 | -16.84% |
| pico2 | mlkem_native | ML-KEM-1024 | decaps_invalid | 1,955,771 | 2,351,744 | -16.84% |
| pico2_rv | mlkem_native | ML-KEM-1024 | keypair | 1,571,558 | 1,960,406 | -19.84% |
| pico2_rv | mlkem_native | ML-KEM-1024 | encaps | 1,681,104 | 2,156,012 | -22.03% |
| pico2_rv | mlkem_native | ML-KEM-1024 | decaps | 2,009,236 | 2,480,946 | -19.01% |
| pico2_rv | mlkem_native | ML-KEM-1024 | decaps_invalid | 2,009,236 | 2,480,946 | -19.01% |
| l4r5zi | mldsa_native | ML-DSA-44 | keypair | 2,443,456 | 2,909,977 | -16.03% |
| l4r5zi | mldsa_native | ML-DSA-44 | sign | 6,058,001 | 7,641,044 | -20.72% |
| l4r5zi | mldsa_native | ML-DSA-44 | verify | 2,481,884 | 3,027,506 | -18.02% |
| l552zeq | mldsa_native | ML-DSA-44 | keypair | 2,233,079 | 2,602,660 | -14.20% |
| l552zeq | mldsa_native | ML-DSA-44 | sign | 5,823,820 | 6,814,696 | -14.54% |
| l552zeq | mldsa_native | ML-DSA-44 | verify | 2,280,824 | 2,688,169 | -15.15% |
| l552zeq_b | mldsa_native | ML-DSA-44 | keypair | 2,233,079 | 2,602,660 | -14.20% |
| l552zeq_b | mldsa_native | ML-DSA-44 | sign | 5,823,820 | 6,814,696 | -14.54% |
| l552zeq_b | mldsa_native | ML-DSA-44 | verify | 2,280,824 | 2,688,169 | -15.15% |
| pico2 | mldsa_native | ML-DSA-44 | keypair | 2,223,746 | 2,599,767 | -14.46% |
| pico2 | mldsa_native | ML-DSA-44 | sign | 5,800,326 | 6,805,798 | -14.77% |
| pico2 | mldsa_native | ML-DSA-44 | verify | 2,271,727 | 2,685,282 | -15.40% |
| pico2_rv | mldsa_native | ML-DSA-44 | keypair | 2,489,275 | 2,870,190 | -13.27% |
| pico2_rv | mldsa_native | ML-DSA-44 | sign | 7,074,403 | 8,376,689 | -15.55% |
| pico2_rv | mldsa_native | ML-DSA-44 | verify | 2,597,680 | 3,051,680 | -14.88% |
| l4r5zi | mldsa_native | ML-DSA-65 | keypair | 4,219,260 | 5,126,901 | -17.70% |
| l4r5zi | mldsa_native | ML-DSA-65 | sign | 9,796,907 | 12,931,063 | -24.24% |
| l4r5zi | mldsa_native | ML-DSA-65 | verify | 4,136,520 | 5,110,638 | -19.06% |
| l552zeq | mldsa_native | ML-DSA-65 | keypair | 3,835,378 | 4,584,021 | -16.33% |
| l552zeq | mldsa_native | ML-DSA-65 | sign | 9,251,447 | 11,548,247 | -19.89% |
| l552zeq | mldsa_native | ML-DSA-65 | verify | 3,800,982 | 4,542,263 | -16.32% |
| l552zeq_b | mldsa_native | ML-DSA-65 | keypair | 3,835,378 | 4,584,021 | -16.33% |
| l552zeq_b | mldsa_native | ML-DSA-65 | sign | 9,251,447 | 11,548,247 | -19.89% |
| l552zeq_b | mldsa_native | ML-DSA-65 | verify | 3,800,982 | 4,542,263 | -16.32% |
| pico2 | mldsa_native | ML-DSA-65 | keypair | 3,817,422 | 4,580,148 | -16.65% |
| pico2 | mldsa_native | ML-DSA-65 | sign | 9,211,694 | 11,539,224 | -20.17% |
| pico2 | mldsa_native | ML-DSA-65 | verify | 3,785,726 | 4,538,604 | -16.59% |
| pico2_rv | mldsa_native | ML-DSA-65 | keypair | 4,259,629 | 5,029,637 | -15.31% |
| pico2_rv | mldsa_native | ML-DSA-65 | sign | 11,205,870 | 14,241,250 | -21.31% |
| pico2_rv | mldsa_native | ML-DSA-65 | verify | 4,305,179 | 5,098,745 | -15.56% |
| l4r5zi | mldsa_native | ML-DSA-87 | keypair | 7,208,432 | 8,696,915 | -17.12% |
| l4r5zi | mldsa_native | ML-DSA-87 | sign | 13,169,272 | 16,904,636 | -22.10% |
| l4r5zi | mldsa_native | ML-DSA-87 | verify | 7,108,822 | 8,772,880 | -18.97% |
| l552zeq | mldsa_native | ML-DSA-87 | keypair | 6,541,762 | 7,785,448 | -15.97% |
| l552zeq | mldsa_native | ML-DSA-87 | sign | 12,382,748 | 15,094,305 | -17.96% |
| l552zeq | mldsa_native | ML-DSA-87 | verify | 6,469,223 | 7,809,811 | -17.17% |
| l552zeq_b | mldsa_native | ML-DSA-87 | keypair | 6,541,762 | 7,785,448 | -15.97% |
| l552zeq_b | mldsa_native | ML-DSA-87 | sign | 12,382,748 | 15,094,305 | -17.96% |
| l552zeq_b | mldsa_native | ML-DSA-87 | verify | 6,469,223 | 7,809,811 | -17.17% |
| pico2 | mldsa_native | ML-DSA-87 | keypair | 6,510,684 | 7,779,864 | -16.31% |
| pico2 | mldsa_native | ML-DSA-87 | sign | 12,326,628 | 15,083,920 | -18.28% |
| pico2 | mldsa_native | ML-DSA-87 | verify | 6,442,268 | 7,804,717 | -17.46% |
| pico2_rv | mldsa_native | ML-DSA-87 | keypair | 7,196,588 | 8,485,446 | -15.19% |
| pico2_rv | mldsa_native | ML-DSA-87 | sign | 14,685,433 | 18,351,287 | -19.98% |
| pico2_rv | mldsa_native | ML-DSA-87 | verify | 7,239,228 | 8,686,761 | -16.66% |

**External μ: sign vs sign_mu (same message and randomness, identical signatures)**

| board | lib | impl | alg | sign median | sign_mu median | μ cost, paired median (min–max) | stack_mode sign / sign_mu | pairs |
| --- | --- | --- | --- | --: | --: | --: | --: | --: |
| l4r5zi | mldsa_native | c | ML-DSA-44 | 6,058,001 | 6,038,802 | 19,181 (19,141–19,221) | 49,792 / 49,416 | 400 |
| l4r5zi | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | 4,403,673 | 4,385,932 | 17,755 (17,715–17,797) | 824 / 792 | 400 |
| l4r5zi | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | 4,899,912 | 4,879,166 | 20,747 (20,708–20,785) | 880 / 848 | 400 |
| l552zeq | mldsa_native | c | ML-DSA-44 | 5,823,820 | 5,806,467 | 17,358 (17,310–17,410) | 49,792 / 49,416 | 400 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | 4,059,268 | 4,043,827 | 15,441 (15,384–15,498) | 824 / 784 | 400 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | 4,657,180 | 4,638,221 | 19,006 (18,952–19,061) | 880 / 840 | 400 |
| l552zeq_b | mldsa_native | c | ML-DSA-44 | 5,823,820 | 5,806,467 | 17,358 (17,310–17,410) | 49,792 / 49,416 | 400 |
| pico2 | mldsa_native | c | ML-DSA-44 | 5,800,326 | 5,783,212 | 17,133 (17,091–17,237) | 49,792 / 49,416 | 400 |
| pico2_rv | mldsa_native | c | ML-DSA-44 | 7,074,403 | 7,055,918 | 18,485 (18,443–18,485) | 49,776 / 49,392 | 400 |
| l4r5zi | mldsa_native | c | ML-DSA-65 | 9,796,907 | 9,777,726 | 19,182 (19,142–19,222) | 73,376 / 73,000 | 400 |
| l4r5zi | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | 7,121,653 | 7,103,897 | 17,756 (17,715–17,796) | 824 / 792 | 400 |
| l4r5zi | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | 7,970,666 | 7,949,922 | 20,744 (20,706–20,784) | 880 / 848 | 400 |
| l552zeq | mldsa_native | c | ML-DSA-65 | 9,251,447 | 9,234,124 | 17,321 (17,273–17,377) | 73,368 / 72,992 | 400 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | 6,487,023 | 6,471,587 | 15,452 (15,394–15,510) | 824 / 784 | 400 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | 7,510,704 | 7,491,668 | 19,032 (18,978–19,080) | 880 / 840 | 400 |
| l552zeq_b | mldsa_native | c | ML-DSA-65 | 9,251,447 | 9,234,124 | 17,321 (17,273–17,377) | 73,368 / 72,992 | 400 |
| pico2 | mldsa_native | c | ML-DSA-65 | 9,211,694 | 9,194,568 | 17,126 (17,089–17,230) | 73,368 / 72,992 | 400 |
| pico2_rv | mldsa_native | c | ML-DSA-65 | 11,205,870 | 11,187,398 | 18,472 (18,472–18,491) | 73,344 / 72,960 | 400 |
| l4r5zi | mldsa_native | c | ML-DSA-87 | 13,169,272 | 13,150,188 | 19,105 (19,062–19,148) | 112,560 / 112,184 | 400 |
| l4r5zi | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | 9,818,447 | 9,800,671 | 17,758 (17,718–17,798) | 824 / 792 | 400 |
| l4r5zi | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | 11,065,074 | 11,044,333 | 20,747 (20,706–20,785) | 880 / 848 | 400 |
| l552zeq | mldsa_native | c | ML-DSA-87 | 12,382,748 | 12,365,468 | 17,281 (17,233–17,328) | 112,560 / 112,184 | 400 |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | 8,839,690 | 8,824,222 | 15,441 (15,386–15,497) | 824 / 784 | 400 |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | 10,342,967 | 10,323,971 | 19,010 (18,958–19,065) | 880 / 840 | 400 |
| l552zeq_b | mldsa_native | c | ML-DSA-87 | 12,382,748 | 12,365,468 | 17,281 (17,233–17,328) | 112,560 / 112,184 | 400 |
| pico2 | mldsa_native | c | ML-DSA-87 | 12,326,628 | 12,309,614 | 17,050 (17,012–17,154) | 112,560 / 112,184 | 400 |
| pico2_rv | mldsa_native | c | ML-DSA-87 | 14,685,433 | 14,667,061 | 18,372 (18,372–18,373) | 112,528 / 112,144 | 400 |

**ML-DSA signing: mean and p99 cycles, mean signing attempts**

Attempts: rejection-loop iterations per signature, by host replay of the run's seed (orchestrator/e1_attempts.py); an iteration counts only if the replayed signature's digest equals the board's (matched / rows). Reference: stage 9e.

| board | lib | impl | alg | op | n | mean cycles | p99 cycles | mean attempts (± sem) | matched / rows | reference | Δ |
| --- | --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --: |
| l4r5zi | mldsa_native | c | ML-DSA-44 | sign | 400 | 7,464,705 | 20,994,842 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l4r5zi | mldsa_native | c | ML-DSA-44 | sign_mu | 400 | 7,445,525 | 20,975,659 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l4r5zi | pqclean | pqclean_c | ML-DSA-44 | sign | 400 | 9,784,075 | 28,712,665 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l4r5zi | pqclean | pqclean_m4keccak | ML-DSA-44 | sign | 400 | 7,400,761 | 22,439,176 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l4r5zi | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign | 400 | 5,442,223 | 14,628,051 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l4r5zi | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign_mu | 400 | 5,424,470 | 14,610,295 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l4r5zi | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign | 400 | 6,072,182 | 16,296,116 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l4r5zi | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign_mu | 400 | 6,051,436 | 16,275,370 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l552zeq | mldsa_native | c | ML-DSA-44 | sign | 400 | 7,152,526 | 20,228,747 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l552zeq | mldsa_native | c | ML-DSA-44 | sign_mu | 400 | 7,135,169 | 20,211,384 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l552zeq | pqclean | pqclean_c | ML-DSA-44 | sign | 400 | 8,725,888 | 25,671,334 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign | 400 | 5,001,414 | 13,501,769 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign_mu | 400 | 4,985,972 | 13,486,329 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign | 400 | 5,760,645 | 15,512,007 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign_mu | 400 | 5,741,640 | 15,492,954 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l552zeq_b | mldsa_native | c | ML-DSA-44 | sign | 400 | 7,152,526 | 20,228,747 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l552zeq_b | mldsa_native | c | ML-DSA-44 | sign_mu | 400 | 7,135,169 | 20,211,384 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-44 | sign | 400 | 8,725,888 | 25,671,334 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| pico2 | mldsa_native | c | ML-DSA-44 | sign | 400 | 7,123,783 | 20,144,984 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| pico2 | mldsa_native | c | ML-DSA-44 | sign_mu | 400 | 7,106,649 | 20,127,813 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| pico2 | pqclean | pqclean_c | ML-DSA-44 | sign | 400 | 8,713,820 | 25,634,393 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-44 | sign | 400 | 7,270,099 | 21,826,160 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| pico2_rv | mldsa_native | c | ML-DSA-44 | sign | 400 | 8,703,966 | 24,903,806 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| pico2_rv | mldsa_native | c | ML-DSA-44 | sign_mu | 400 | 8,685,482 | 24,885,321 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| pico2_rv | pqclean | pqclean_c | ML-DSA-44 | sign | 400 | 10,771,909 | 32,315,887 | 4.598 ± 0.199 | 400 / 400 | 4.361 | +5.4% |
| l4r5zi | mldsa_native | c | ML-DSA-65 | sign | 400 | 11,930,995 | 33,741,990 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l4r5zi | mldsa_native | c | ML-DSA-65 | sign_mu | 400 | 11,911,812 | 33,722,811 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l4r5zi | pqclean | pqclean_c | ML-DSA-65 | sign | 400 | 15,768,658 | 46,242,261 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l4r5zi | pqclean | pqclean_m4keccak | ML-DSA-65 | sign | 400 | 12,035,792 | 37,097,812 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l4r5zi | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign | 400 | 8,479,081 | 22,211,088 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l4r5zi | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign_mu | 400 | 8,461,325 | 22,193,298 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l4r5zi | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign | 400 | 9,463,249 | 24,638,482 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l4r5zi | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign_mu | 400 | 9,442,505 | 24,617,737 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l552zeq | mldsa_native | c | ML-DSA-65 | sign | 400 | 11,304,262 | 32,214,101 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l552zeq | mldsa_native | c | ML-DSA-65 | sign_mu | 400 | 11,286,941 | 32,196,789 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | sign | 400 | 14,098,333 | 41,488,206 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign | 400 | 7,756,295 | 20,504,110 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign_mu | 400 | 7,740,843 | 20,488,649 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign | 400 | 8,942,797 | 23,430,174 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign_mu | 400 | 8,923,765 | 23,411,142 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l552zeq_b | mldsa_native | c | ML-DSA-65 | sign | 400 | 11,304,262 | 32,214,101 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l552zeq_b | mldsa_native | c | ML-DSA-65 | sign_mu | 400 | 11,286,941 | 32,196,789 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-65 | sign | 400 | 14,098,333 | 41,488,206 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| pico2 | mldsa_native | c | ML-DSA-65 | sign | 400 | 11,255,498 | 32,073,546 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| pico2 | mldsa_native | c | ML-DSA-65 | sign_mu | 400 | 11,238,371 | 32,056,420 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | sign | 400 | 14,087,571 | 41,459,100 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-65 | sign | 400 | 11,829,412 | 35,917,012 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| pico2_rv | mldsa_native | c | ML-DSA-65 | sign | 400 | 13,791,158 | 40,100,233 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| pico2_rv | mldsa_native | c | ML-DSA-65 | sign_mu | 400 | 13,772,686 | 40,081,761 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| pico2_rv | pqclean | pqclean_c | ML-DSA-65 | sign | 400 | 17,561,199 | 53,238,622 | 5.370 ± 0.232 | 400 / 400 | 5.137 | +4.5% |
| l4r5zi | mldsa_native | c | ML-DSA-87 | sign | 400 | 15,177,734 | 41,797,174 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l4r5zi | mldsa_native | c | ML-DSA-87 | sign_mu | 400 | 15,158,630 | 41,778,104 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l4r5zi | pqclean | pqclean_c | ML-DSA-87 | sign | 400 | 19,641,171 | 55,490,710 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l4r5zi | pqclean | pqclean_m4keccak | ML-DSA-87 | sign | 400 | 14,416,473 | 44,171,431 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l4r5zi | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign | 400 | 11,049,163 | 26,775,696 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l4r5zi | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign_mu | 400 | 11,031,405 | 26,757,971 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l4r5zi | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign | 400 | 12,420,565 | 29,771,134 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l4r5zi | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign_mu | 400 | 12,399,818 | 29,750,422 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l552zeq | mldsa_native | c | ML-DSA-87 | sign | 400 | 14,321,153 | 40,060,017 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l552zeq | mldsa_native | c | ML-DSA-87 | sign_mu | 400 | 14,303,872 | 40,042,742 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l552zeq | pqclean | pqclean_c | ML-DSA-87 | sign | 400 | 17,554,929 | 49,795,324 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign | 400 | 9,982,437 | 24,538,956 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign_mu | 400 | 9,966,997 | 24,523,562 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign | 400 | 11,636,104 | 28,150,116 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign_mu | 400 | 11,617,093 | 28,131,057 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l552zeq_b | mldsa_native | c | ML-DSA-87 | sign | 400 | 14,321,153 | 40,060,017 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l552zeq_b | mldsa_native | c | ML-DSA-87 | sign_mu | 400 | 14,303,872 | 40,042,742 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| l552zeq_b | pqclean | pqclean_c | ML-DSA-87 | sign | 400 | 17,554,929 | 49,795,324 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| pico2 | mldsa_native | c | ML-DSA-87 | sign | 400 | 14,256,656 | 39,883,195 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| pico2 | mldsa_native | c | ML-DSA-87 | sign_mu | 400 | 14,239,603 | 39,866,141 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| pico2 | pqclean | pqclean_c | ML-DSA-87 | sign | 400 | 17,542,997 | 49,763,213 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-87 | sign | 400 | 14,385,058 | 42,906,573 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| pico2_rv | mldsa_native | c | ML-DSA-87 | sign | 400 | 17,110,702 | 49,329,646 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| pico2_rv | mldsa_native | c | ML-DSA-87 | sign_mu | 400 | 17,092,330 | 49,311,274 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |
| pico2_rv | pqclean | pqclean_c | ML-DSA-87 | sign | 400 | 21,611,627 | 64,344,155 | 3.928 ± 0.162 | 400 / 400 | 3.905 | +0.6% |

**Measured peak stack (bytes; stack_max, the deepest iteration) and secret-key size**

Peak: the deepest painted-stack reading over all iterations (a SysTick frame may add up to 104 B). Secret key: seed form (FIPS 203 d‖z, FIPS 204 ξ) / expanded, as the harness stores it.

| board | lib | impl | alg | ops | measured peak stack | secret key seed / expanded (B) |
| --- | --- | --- | --- | --- | --: | --: |
| L4R5ZI (M4) | mlkem_native | c | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 9,544 / 12,184 / 12,944 / 12,944 | 64 / 1,632 |
| L4R5ZI (M4) | pqclean | pqclean_c | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 6,272 / 8,904 / 9,680 / 9,680 | 64 / 1,632 |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 6,224 / 8,784 / 9,632 / 9,632 | 64 / 1,632 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 880 / 920 / 928 / 928 | 64 / 1,632 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 936 / 976 / 984 / 984 | 64 / 1,632 |
| L552ZE-Q (M33) | mlkem_native | c | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 9,544 / 12,184 / 12,944 / 12,944 | 64 / 1,632 |
| L552ZE-Q (M33) | pqclean | pqclean_c | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 6,280 / 8,912 / 9,680 / 9,680 | 64 / 1,632 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 880 / 920 / 920 / 920 | 64 / 1,632 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 936 / 976 / 976 / 976 | 64 / 1,632 |
| L552ZE-Q #2 (M33) | mlkem_native | c | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 9,544 / 12,184 / 12,944 / 12,944 | 64 / 1,632 |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 6,280 / 8,912 / 9,680 / 9,680 | 64 / 1,632 |
| Pico 2 (M33) | mlkem_native | c | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 9,544 / 12,184 / 12,944 / 12,944 | 64 / 1,632 |
| Pico 2 (M33) | pqclean | pqclean_c | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 6,280 / 8,912 / 9,680 / 9,680 | 64 / 1,632 |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 6,232 / 8,864 / 9,632 / 9,632 | 64 / 1,632 |
| Pico 2 (Hazard3) | mlkem_native | c | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 9,424 / 12,080 / 12,816 / 12,816 | 64 / 1,632 |
| Pico 2 (Hazard3) | pqclean | pqclean_c | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 6,312 / 8,916 / 9,700 / 9,700 | 64 / 1,632 |
| L4R5ZI (M4) | libcrux | libcrux | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 51,320 / 51,128 / 50,624 / 50,680 | 64 / 2,400 |
| L4R5ZI (M4) | libcrux | libcrux_os | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 47,360 / 48,184 / 47,168 / 47,112 | 64 / 2,400 |
| L4R5ZI (M4) | mlkem_native | c | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 14,216 / 17,360 / 18,440 / 18,440 | 64 / 2,400 |
| L4R5ZI (M4) | pqclean | pqclean_c | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 10,368 / 13,504 / 14,616 / 14,600 | 64 / 2,400 |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 10,320 / 13,456 / 14,552 / 14,552 | 64 / 2,400 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 880 / 920 / 928 / 928 | 64 / 2,400 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 936 / 976 / 984 / 984 | 64 / 2,400 |
| L552ZE-Q (M33) | libcrux | libcrux_os | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 47,312 / 48,232 / 47,112 / 47,216 | 64 / 2,400 |
| L552ZE-Q (M33) | mlkem_native | c | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 14,216 / 17,360 / 18,440 / 18,440 | 64 / 2,400 |
| L552ZE-Q (M33) | pqclean | pqclean_c | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 10,376 / 13,512 / 14,600 / 14,600 | 64 / 2,400 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 880 / 920 / 920 / 920 | 64 / 2,400 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 936 / 976 / 976 / 976 | 64 / 2,400 |
| L552ZE-Q #2 (M33) | mlkem_native | c | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 14,216 / 17,360 / 18,440 / 18,440 | 64 / 2,400 |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 10,376 / 13,512 / 14,600 / 14,600 | 64 / 2,400 |
| Pico 2 (M33) | mlkem_native | c | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 14,216 / 17,360 / 18,440 / 18,440 | 64 / 2,400 |
| Pico 2 (M33) | pqclean | pqclean_c | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 10,376 / 13,512 / 14,600 / 14,600 | 64 / 2,400 |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 10,328 / 13,464 / 14,552 / 14,552 | 64 / 2,400 |
| Pico 2 (Hazard3) | mlkem_native | c | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 14,096 / 17,232 / 18,288 / 18,288 | 64 / 2,400 |
| Pico 2 (Hazard3) | pqclean | pqclean_c | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 10,372 / 13,508 / 14,612 / 14,612 | 64 / 2,400 |
| L4R5ZI (M4) | libcrux | libcrux | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 73,464 / 75,448 / 74,008 / 74,112 | 64 / 3,168 |
| L4R5ZI (M4) | libcrux | libcrux_os | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 68,384 / 71,632 / 69,592 / 69,592 | 64 / 3,168 |
| L4R5ZI (M4) | mlkem_native | c | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 19,272 / 22,928 / 24,488 / 24,488 | 64 / 3,168 |
| L4R5ZI (M4) | pqclean | pqclean_c | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 15,400 / 18,952 / 20,528 / 20,528 | 64 / 3,168 |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 15,232 / 18,880 / 20,456 / 20,456 | 64 / 3,168 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 880 / 920 / 928 / 928 | 64 / 3,168 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 936 / 976 / 984 / 984 | 64 / 3,168 |
| L552ZE-Q (M33) | libcrux | libcrux_os | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 68,280 / 71,560 / 69,696 / 69,592 | 64 / 3,168 |
| L552ZE-Q (M33) | mlkem_native | c | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 19,272 / 22,936 / 24,496 / 24,496 | 64 / 3,168 |
| L552ZE-Q (M33) | pqclean | pqclean_c | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 15,304 / 18,880 / 20,520 / 20,520 | 64 / 3,168 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 880 / 816 / 920 / 816 | 64 / 3,168 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 832 / 976 / 976 / 976 | 64 / 3,168 |
| L552ZE-Q #2 (M33) | mlkem_native | c | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 19,272 / 22,936 / 24,496 / 24,496 | 64 / 3,168 |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 15,304 / 18,880 / 20,520 / 20,520 | 64 / 3,168 |
| Pico 2 (M33) | mlkem_native | c | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 19,272 / 22,936 / 24,496 / 24,496 | 64 / 3,168 |
| Pico 2 (M33) | pqclean | pqclean_c | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 15,304 / 18,952 / 20,520 / 20,520 | 64 / 3,168 |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 15,232 / 18,880 / 20,448 / 20,448 | 64 / 3,168 |
| Pico 2 (Hazard3) | mlkem_native | c | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 19,152 / 22,800 / 24,336 / 24,336 | 64 / 3,168 |
| Pico 2 (Hazard3) | pqclean | pqclean_c | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 15,248 / 18,848 / 20,432 / 20,432 | 64 / 3,168 |
| L4R5ZI (M4) | mldsa_native | c | ML-DSA-44 | keypair / sign / verify / sign_mu | 28,120 / 49,896 / 30,144 / 49,520 | 32 / 2,560 |
| L4R5ZI (M4) | pqclean | pqclean_c | ML-DSA-44 | keypair / sign / verify | 38,424 / 51,928 / 36,120 | 32 / 2,560 |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | ML-DSA-44 | keypair / sign / verify | 38,408 / 52,112 / 36,304 | 32 / 2,560 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | keypair / sign / verify / sign_mu | 720 / 928 / 792 / 896 | 32 / 2,560 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | keypair / sign / verify / sign_mu | 776 / 984 / 856 / 952 | 32 / 2,560 |
| L552ZE-Q (M33) | mldsa_native | c | ML-DSA-44 | keypair / sign / verify / sign_mu | 28,120 / 49,896 / 30,144 / 49,520 | 32 / 2,560 |
| L552ZE-Q (M33) | pqclean | pqclean_c | ML-DSA-44 | keypair / sign / verify | 38,424 / 51,928 / 36,120 | 32 / 2,560 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | keypair / sign / verify / sign_mu | 720 / 928 / 776 / 872 | 32 / 2,560 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | keypair / sign / verify / sign_mu | 776 / 984 / 848 / 944 | 32 / 2,560 |
| L552ZE-Q #2 (M33) | mldsa_native | c | ML-DSA-44 | keypair / sign / verify / sign_mu | 28,120 / 49,896 / 30,144 / 49,520 | 32 / 2,560 |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | ML-DSA-44 | keypair / sign / verify | 38,424 / 51,928 / 36,120 | 32 / 2,560 |
| Pico 2 (M33) | mldsa_native | c | ML-DSA-44 | keypair / sign / verify / sign_mu | 28,120 / 49,896 / 30,144 / 49,520 | 32 / 2,560 |
| Pico 2 (M33) | pqclean | pqclean_c | ML-DSA-44 | keypair / sign / verify | 38,424 / 51,928 / 36,120 | 32 / 2,560 |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | ML-DSA-44 | keypair / sign / verify | 38,408 / 52,112 / 36,304 | 32 / 2,560 |
| Pico 2 (Hazard3) | mldsa_native | c | ML-DSA-44 | keypair / sign / verify / sign_mu | 28,064 / 49,776 / 30,016 / 49,392 | 32 / 2,560 |
| Pico 2 (Hazard3) | pqclean | pqclean_c | ML-DSA-44 | keypair / sign / verify | 38,304 / 51,792 / 36,016 | 32 / 2,560 |
| L4R5ZI (M4) | mldsa_native | c | ML-DSA-65 | keypair / sign / verify / sign_mu | 43,496 / 73,480 / 45,544 / 73,104 | 32 / 4,032 |
| L4R5ZI (M4) | pqclean | pqclean_c | ML-DSA-65 | keypair / sign / verify | 60,952 / 79,576 / 57,656 | 32 / 4,032 |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | ML-DSA-65 | keypair / sign / verify | 60,936 / 79,760 / 57,840 | 32 / 4,032 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | keypair / sign / verify / sign_mu | 720 / 928 / 792 / 888 | 32 / 4,032 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | keypair / sign / verify / sign_mu | 776 / 984 / 848 / 952 | 32 / 4,032 |
| L552ZE-Q (M33) | mldsa_native | c | ML-DSA-65 | keypair / sign / verify / sign_mu | 43,488 / 73,472 / 45,536 / 73,096 | 32 / 4,032 |
| L552ZE-Q (M33) | pqclean | pqclean_c | ML-DSA-65 | keypair / sign / verify | 60,952 / 79,576 / 57,656 | 32 / 4,032 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | keypair / sign / verify / sign_mu | 720 / 928 / 776 / 888 | 32 / 4,032 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | keypair / sign / verify / sign_mu | 776 / 984 / 832 / 944 | 32 / 4,032 |
| L552ZE-Q #2 (M33) | mldsa_native | c | ML-DSA-65 | keypair / sign / verify / sign_mu | 43,488 / 73,472 / 45,536 / 73,096 | 32 / 4,032 |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | ML-DSA-65 | keypair / sign / verify | 60,952 / 79,576 / 57,656 | 32 / 4,032 |
| Pico 2 (M33) | mldsa_native | c | ML-DSA-65 | keypair / sign / verify / sign_mu | 43,488 / 73,472 / 45,536 / 73,096 | 32 / 4,032 |
| Pico 2 (M33) | pqclean | pqclean_c | ML-DSA-65 | keypair / sign / verify | 60,952 / 79,576 / 57,656 | 32 / 4,032 |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | ML-DSA-65 | keypair / sign / verify | 60,936 / 79,760 / 57,840 | 32 / 4,032 |
| Pico 2 (Hazard3) | mldsa_native | c | ML-DSA-65 | keypair / sign / verify / sign_mu | 43,440 / 73,344 / 45,392 / 72,960 | 32 / 4,032 |
| Pico 2 (Hazard3) | pqclean | pqclean_c | ML-DSA-65 | keypair / sign / verify | 60,848 / 79,456 / 57,568 | 32 / 4,032 |
| L4R5ZI (M4) | mldsa_native | c | ML-DSA-87 | keypair / sign / verify / sign_mu | 72,184 / 112,664 / 74,488 / 112,288 | 32 / 4,896 |
| L4R5ZI (M4) | pqclean | pqclean_c | ML-DSA-87 | keypair / sign / verify | 97,816 / 122,584 / 92,760 | 32 / 4,896 |
| L4R5ZI (M4) | pqclean | pqclean_m4keccak | ML-DSA-87 | keypair / sign / verify | 97,800 / 122,768 / 92,944 | 32 / 4,896 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | keypair / sign / verify / sign_mu | 720 / 928 / 800 / 896 | 32 / 4,896 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | keypair / sign / verify / sign_mu | 776 / 984 / 856 / 944 | 32 / 4,896 |
| L552ZE-Q (M33) | mldsa_native | c | ML-DSA-87 | keypair / sign / verify / sign_mu | 72,176 / 112,664 / 74,488 / 112,288 | 32 / 4,896 |
| L552ZE-Q (M33) | pqclean | pqclean_c | ML-DSA-87 | keypair / sign / verify | 97,816 / 122,584 / 92,760 | 32 / 4,896 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | keypair / sign / verify / sign_mu | 720 / 928 / 776 / 872 | 32 / 4,896 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | keypair / sign / verify / sign_mu | 776 / 984 / 832 / 944 | 32 / 4,896 |
| L552ZE-Q #2 (M33) | mldsa_native | c | ML-DSA-87 | keypair / sign / verify / sign_mu | 72,176 / 112,664 / 74,488 / 112,288 | 32 / 4,896 |
| L552ZE-Q #2 (M33) | pqclean | pqclean_c | ML-DSA-87 | keypair / sign / verify | 97,816 / 122,584 / 92,760 | 32 / 4,896 |
| Pico 2 (M33) | mldsa_native | c | ML-DSA-87 | keypair / sign / verify / sign_mu | 72,176 / 112,664 / 74,488 / 112,288 | 32 / 4,896 |
| Pico 2 (M33) | pqclean | pqclean_c | ML-DSA-87 | keypair / sign / verify | 97,816 / 122,584 / 92,760 | 32 / 4,896 |
| Pico 2 (M33) | pqclean | pqclean_m4keccak | ML-DSA-87 | keypair / sign / verify | 97,800 / 122,768 / 92,944 | 32 / 4,896 |
| Pico 2 (Hazard3) | mldsa_native | c | ML-DSA-87 | keypair / sign / verify / sign_mu | 72,112 / 112,528 / 74,352 / 112,144 | 32 / 4,896 |
| Pico 2 (Hazard3) | pqclean | pqclean_c | ML-DSA-87 | keypair / sign / verify | 97,712 / 122,464 / 92,688 | 32 / 4,896 |

**RAM: the stack's mode + working memory off the stack (bytes)**

membuf: the library works in a static caller buffer (registry `membuf_bytes`). heap: the operation's heap peak, bytes the library requested (`#heap` trailer lines; wolfCrypt with WOLFSSL_SMALL_STACK, counted by the E2 client's allocator hooks).

| board | lib | impl | alg | ops | stack (mode) | kind | buffer / heap peak | stack + that |
| --- | --- | --- | --- | --- | --: | --- | --: | --: |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 776 / 816 / 824 / 824 | heap | 8,602 / 12,186 / 12,954 / 12,954 | 9,378 / 13,002 / 13,778 / 13,778 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 832 / 872 / 880 / 880 | heap | 8,602 / 12,186 / 12,954 / 12,954 | 9,434 / 13,058 / 13,834 / 13,834 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 776 / 816 / 816 / 816 | heap | 8,602 / 12,186 / 12,954 / 12,954 | 9,378 / 13,002 / 13,770 / 13,770 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | keypair / encaps / decaps / decaps_invalid | 832 / 872 / 872 / 872 | heap | 8,602 / 12,186 / 12,954 / 12,954 | 9,434 / 13,058 / 13,826 / 13,826 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 776 / 816 / 824 / 824 | heap | 11,674 / 16,282 / 17,370 / 17,370 | 12,450 / 17,098 / 18,194 / 18,194 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 832 / 872 / 880 / 880 | heap | 11,674 / 16,282 / 17,370 / 17,370 | 12,506 / 17,154 / 18,250 / 18,250 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 776 / 816 / 816 / 816 | heap | 11,674 / 16,282 / 17,370 / 17,370 | 12,450 / 17,098 / 18,186 / 18,186 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | keypair / encaps / decaps / decaps_invalid | 832 / 872 / 872 / 872 | heap | 11,674 / 16,282 / 17,370 / 17,370 | 12,506 / 17,154 / 18,242 / 18,242 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 776 / 816 / 824 / 824 | heap | 15,770 / 21,402 / 22,970 / 22,970 | 16,546 / 22,218 / 23,794 / 23,794 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 832 / 872 / 880 / 880 | heap | 15,770 / 21,402 / 22,970 / 22,970 | 16,602 / 22,274 / 23,850 / 23,850 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 776 / 816 / 816 / 816 | heap | 15,770 / 21,402 / 22,970 / 22,970 | 16,546 / 22,218 / 23,786 / 23,786 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | keypair / encaps / decaps / decaps_invalid | 832 / 872 / 872 / 872 | heap | 15,770 / 21,402 / 22,970 / 22,970 | 16,602 / 22,274 / 23,842 / 23,842 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | keypair / sign / verify / sign_mu | 616 / 824 / 696 / 792 | heap | 37,424 / 59,248 / 38,448 / 59,248 | 38,040 / 60,072 / 39,144 / 60,040 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | keypair / sign / verify / sign_mu | 672 / 880 / 752 / 848 | heap | 37,424 / 59,248 / 38,448 / 59,248 | 38,096 / 60,128 / 39,200 / 60,096 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | keypair / sign / verify / sign_mu | 616 / 824 / 688 / 784 | heap | 37,424 / 59,248 / 38,448 / 59,248 | 38,040 / 60,072 / 39,136 / 60,032 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | keypair / sign / verify / sign_mu | 672 / 880 / 744 / 840 | heap | 37,424 / 59,248 / 38,448 / 59,248 | 38,096 / 60,128 / 39,192 / 60,088 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | keypair / sign / verify / sign_mu | 616 / 824 / 696 / 792 | heap | 56,880 / 86,896 / 57,904 / 86,896 | 57,496 / 87,720 / 58,600 / 87,688 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | keypair / sign / verify / sign_mu | 672 / 880 / 752 / 848 | heap | 56,880 / 86,896 / 57,904 / 86,896 | 57,552 / 87,776 / 58,656 / 87,744 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | keypair / sign / verify / sign_mu | 616 / 824 / 688 / 784 | heap | 56,880 / 86,896 / 57,904 / 86,896 | 57,496 / 87,720 / 58,592 / 87,680 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | keypair / sign / verify / sign_mu | 672 / 880 / 744 / 840 | heap | 56,880 / 86,896 / 57,904 / 86,896 | 57,552 / 87,776 / 58,648 / 87,736 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | keypair / sign / verify / sign_mu | 616 / 824 / 696 / 792 | heap | 89,648 / 129,904 / 90,672 / 129,904 | 90,264 / 130,728 / 91,368 / 130,696 |
| L4R5ZI (M4) | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | keypair / sign / verify / sign_mu | 672 / 880 / 752 / 848 | heap | 89,648 / 129,904 / 90,672 / 129,904 | 90,320 / 130,784 / 91,424 / 130,752 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | keypair / sign / verify / sign_mu | 616 / 824 / 688 / 784 | heap | 89,648 / 129,904 / 90,672 / 129,904 | 90,264 / 130,728 / 91,360 / 130,688 |
| L552ZE-Q (M33) | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | keypair / sign / verify / sign_mu | 672 / 880 / 744 / 840 | heap | 89,648 / 129,904 / 90,672 / 129,904 | 90,320 / 130,784 / 91,416 / 130,744 |

**Cycles by clock: same build at a non-ref clock vs CLOCK=ref (median)**

A ratio above 1 is the cost of flash wait states (and what the cache does not hide) at the higher clock; ms at each run's measured clock. Attempts for sign rows as in the signing table.

| board | lib | impl | alg | op | clock | n | median | ref median | ratio | ms | ref ms | mean | p99 | mean attempts (matched / rows) |
| --- | --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --: | --: | --: | --: |
| l552zeq | mlkem_native | c | ML-KEM-512 | keypair | 110 MHz | 400 | 619,434 | 613,746 | 1.009 | 5.62 | 30.65 | 621,069 | 685,213 |  |
| l552zeq | mlkem_native | c | ML-KEM-512 | encaps | 110 MHz | 400 | 720,150 | 713,654 | 1.009 | 6.54 | 35.64 | 721,786 | 785,905 |  |
| l552zeq | mlkem_native | c | ML-KEM-512 | decaps | 110 MHz | 400 | 903,201 | 894,574 | 1.010 | 8.20 | 44.68 | 904,830 | 969,010 |  |
| l552zeq | mlkem_native | c | ML-KEM-512 | decaps_invalid | 110 MHz | 400 | 902,836 | 894,528 | 1.009 | 8.19 | 44.67 | 904,472 | 968,742 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-512 | keypair | 110 MHz | 400 | 718,710 | 711,487 | 1.010 | 6.52 | 35.53 | 719,124 | 735,632 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-512 | encaps | 110 MHz | 400 | 827,757 | 820,548 | 1.009 | 7.51 | 40.98 | 828,167 | 844,758 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-512 | decaps | 110 MHz | 400 | 1,017,514 | 1,008,000 | 1.009 | 9.24 | 50.34 | 1,017,926 | 1,034,508 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-512 | decaps_invalid | 110 MHz | 400 | 1,018,030 | 1,008,064 | 1.010 | 9.24 | 50.34 | 1,018,442 | 1,034,951 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | keypair | 110 MHz | 400 | 513,526 | 501,603 | 1.024 | 4.66 | 25.03 | 513,877 | 527,750 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | encaps | 110 MHz | 400 | 518,574 | 506,218 | 1.024 | 4.71 | 25.26 | 518,925 | 532,879 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | decaps | 110 MHz | 400 | 673,503 | 653,140 | 1.031 | 6.11 | 32.59 | 673,851 | 687,675 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | decaps_invalid | 110 MHz | 400 | 672,169 | 653,026 | 1.029 | 6.10 | 32.58 | 672,515 | 686,405 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | keypair | 110 MHz | 400 | 658,825 | 644,855 | 1.022 | 5.98 | 32.17 | 659,269 | 677,007 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | encaps | 110 MHz | 400 | 686,342 | 672,582 | 1.020 | 6.23 | 33.56 | 686,784 | 704,555 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | decaps | 110 MHz | 400 | 897,774 | 872,964 | 1.028 | 8.15 | 43.55 | 898,214 | 915,985 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | decaps_invalid | 110 MHz | 400 | 896,577 | 872,865 | 1.027 | 8.14 | 43.55 | 897,019 | 914,788 |  |
| pico2 | mlkem_native | c | ML-KEM-512 | keypair | 150 MHz | 400 | 611,303 | 611,302 | 1.000 | 4.08 | 30.56 | 612,920 | 676,455 |  |
| pico2 | mlkem_native | c | ML-KEM-512 | encaps | 150 MHz | 400 | 711,184 | 711,185 | 1.000 | 4.74 | 35.56 | 712,803 | 776,337 |  |
| pico2 | mlkem_native | c | ML-KEM-512 | decaps | 150 MHz | 399 | 891,428 | 891,428 | 1.000 | 5.94 | 44.57 | 893,050 | 956,649 |  |
| pico2 | mlkem_native | c | ML-KEM-512 | decaps_invalid | 150 MHz | 399 | 891,428 | 891,432 | 1.000 | 5.94 | 44.57 | 893,050 | 956,649 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-512 | keypair | 150 MHz | 400 | 708,757 | 708,755 | 1.000 | 4.72 | 35.44 | 709,158 | 725,336 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-512 | encaps | 150 MHz | 400 | 817,940 | 817,940 | 1.000 | 5.45 | 40.90 | 818,343 | 834,521 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-512 | decaps | 150 MHz | 400 | 1,006,490 | 1,006,492 | 1.000 | 6.71 | 50.32 | 1,006,893 | 1,023,071 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-512 | decaps_invalid | 150 MHz | 400 | 1,006,490 | 1,006,490 | 1.000 | 6.71 | 50.32 | 1,006,893 | 1,023,071 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-512 | keypair | 150 MHz | 400 | 599,171 | 599,169 | 1.000 | 3.99 | 29.96 | 599,480 | 612,030 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-512 | encaps | 150 MHz | 399 | 712,587 | 712,587 | 1.000 | 4.75 | 35.63 | 712,897 | 725,507 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-512 | decaps | 150 MHz | 400 | 880,197 | 880,197 | 1.000 | 5.87 | 44.01 | 880,507 | 893,056 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-512 | decaps_invalid | 150 MHz | 399 | 880,197 | 880,197 | 1.000 | 5.87 | 44.01 | 880,507 | 893,117 |  |
| pico2_rv | mlkem_native | c | ML-KEM-512 | keypair | 150 MHz | 400 | 630,942 | 633,960 | 0.995 | 4.21 | 31.70 | 632,683 | 701,002 |  |
| pico2_rv | mlkem_native | c | ML-KEM-512 | encaps | 150 MHz | 399 | 723,253 | 717,378 | 1.008 | 4.82 | 35.87 | 725,000 | 793,387 |  |
| pico2_rv | mlkem_native | c | ML-KEM-512 | decaps | 150 MHz | 400 | 907,826 | 899,910 | 1.009 | 6.05 | 45.00 | 909,569 | 977,880 |  |
| pico2_rv | mlkem_native | c | ML-KEM-512 | decaps_invalid | 150 MHz | 399 | 907,826 | 899,910 | 1.009 | 6.05 | 45.00 | 909,573 | 977,960 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-512 | keypair | 150 MHz | 400 | 759,832 | 759,714 | 1.000 | 5.07 | 37.99 | 760,270 | 777,752 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-512 | encaps | 150 MHz | 400 | 864,860 | 866,780 | 0.998 | 5.77 | 43.34 | 865,297 | 882,780 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-512 | decaps | 150 MHz | 400 | 1,057,522 | 1,061,386 | 0.996 | 7.05 | 53.07 | 1,057,960 | 1,075,443 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-512 | decaps_invalid | 150 MHz | 400 | 1,057,522 | 1,061,386 | 0.996 | 7.05 | 53.07 | 1,057,960 | 1,075,443 |  |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | keypair | 110 MHz | 400 | 3,383,184 | 3,314,005 | 1.021 | 30.70 | 165.41 | 3,389,368 | 3,469,522 |  |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | encaps | 110 MHz | 400 | 4,111,712 | 4,028,202 | 1.021 | 37.31 | 201.06 | 4,117,908 | 4,198,113 |  |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | decaps | 110 MHz | 400 | 5,200,762 | 5,086,378 | 1.022 | 47.20 | 253.88 | 5,206,965 | 5,286,937 |  |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | decaps_invalid | 110 MHz | 400 | 5,200,666 | 5,086,352 | 1.022 | 47.20 | 253.88 | 5,206,845 | 5,286,918 |  |
| l552zeq | mlkem_native | c | ML-KEM-768 | keypair | 110 MHz | 400 | 1,010,546 | 1,001,887 | 1.009 | 9.17 | 50.03 | 1,015,170 | 1,076,837 |  |
| l552zeq | mlkem_native | c | ML-KEM-768 | encaps | 110 MHz | 400 | 1,113,882 | 1,105,030 | 1.008 | 10.11 | 55.19 | 1,118,511 | 1,180,260 |  |
| l552zeq | mlkem_native | c | ML-KEM-768 | decaps | 110 MHz | 400 | 1,363,594 | 1,351,901 | 1.009 | 12.38 | 67.51 | 1,368,226 | 1,429,909 |  |
| l552zeq | mlkem_native | c | ML-KEM-768 | decaps_invalid | 110 MHz | 400 | 1,362,752 | 1,351,816 | 1.008 | 12.37 | 67.51 | 1,367,382 | 1,429,222 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | keypair | 110 MHz | 400 | 1,180,682 | 1,169,762 | 1.009 | 10.72 | 58.42 | 1,181,882 | 1,197,951 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | encaps | 110 MHz | 400 | 1,353,914 | 1,342,258 | 1.009 | 12.29 | 67.03 | 1,355,107 | 1,371,191 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | decaps | 110 MHz | 400 | 1,603,592 | 1,589,888 | 1.009 | 14.56 | 79.40 | 1,604,788 | 1,620,901 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 110 MHz | 400 | 1,603,928 | 1,589,932 | 1.009 | 14.56 | 79.40 | 1,605,131 | 1,621,215 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | keypair | 110 MHz | 400 | 813,462 | 796,900 | 1.021 | 7.38 | 39.76 | 814,486 | 828,155 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | encaps | 110 MHz | 400 | 846,688 | 830,342 | 1.020 | 7.68 | 41.43 | 847,717 | 861,404 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | decaps | 110 MHz | 400 | 1,062,738 | 1,038,361 | 1.023 | 9.65 | 51.80 | 1,063,770 | 1,077,440 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | decaps_invalid | 110 MHz | 400 | 1,061,392 | 1,038,250 | 1.022 | 9.63 | 51.80 | 1,062,416 | 1,076,085 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | keypair | 110 MHz | 400 | 1,057,692 | 1,042,499 | 1.015 | 9.60 | 52.01 | 1,058,960 | 1,075,925 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | encaps | 110 MHz | 400 | 1,130,314 | 1,115,776 | 1.013 | 10.26 | 55.67 | 1,131,583 | 1,148,551 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | decaps | 110 MHz | 400 | 1,425,649 | 1,399,947 | 1.018 | 12.94 | 69.84 | 1,426,922 | 1,443,948 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | decaps_invalid | 110 MHz | 400 | 1,424,508 | 1,399,850 | 1.018 | 12.93 | 69.84 | 1,425,783 | 1,442,807 |  |
| pico2 | mlkem_native | c | ML-KEM-768 | keypair | 150 MHz | 400 | 997,393 | 997,390 | 1.000 | 6.65 | 49.87 | 1,001,952 | 1,062,848 |  |
| pico2 | mlkem_native | c | ML-KEM-768 | encaps | 150 MHz | 400 | 1,100,752 | 1,100,754 | 1.000 | 7.34 | 55.04 | 1,105,315 | 1,166,199 |  |
| pico2 | mlkem_native | c | ML-KEM-768 | decaps | 150 MHz | 400 | 1,346,500 | 1,346,500 | 1.000 | 8.98 | 67.32 | 1,351,064 | 1,411,947 |  |
| pico2 | mlkem_native | c | ML-KEM-768 | decaps_invalid | 150 MHz | 400 | 1,346,500 | 1,346,502 | 1.000 | 8.98 | 67.32 | 1,351,064 | 1,411,972 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | keypair | 150 MHz | 400 | 1,165,511 | 1,165,515 | 1.000 | 7.77 | 58.27 | 1,166,678 | 1,182,439 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | encaps | 150 MHz | 400 | 1,337,902 | 1,337,901 | 1.000 | 8.92 | 66.89 | 1,339,069 | 1,354,830 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | decaps | 150 MHz | 400 | 1,587,248 | 1,587,252 | 1.000 | 10.58 | 79.36 | 1,588,416 | 1,604,176 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 150 MHz | 400 | 1,587,247 | 1,587,250 | 1.000 | 10.58 | 79.36 | 1,588,416 | 1,604,211 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-768 | keypair | 150 MHz | 400 | 994,182 | 994,182 | 1.000 | 6.63 | 49.71 | 995,080 | 1,007,389 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-768 | encaps | 150 MHz | 400 | 1,162,246 | 1,162,246 | 1.000 | 7.75 | 58.11 | 1,163,141 | 1,175,450 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-768 | decaps | 150 MHz | 400 | 1,382,140 | 1,382,140 | 1.000 | 9.21 | 69.11 | 1,383,038 | 1,395,347 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-768 | decaps_invalid | 150 MHz | 400 | 1,382,141 | 1,382,141 | 1.000 | 9.21 | 69.11 | 1,383,038 | 1,395,347 |  |
| pico2_rv | mlkem_native | c | ML-KEM-768 | keypair | 150 MHz | 399 | 1,041,503 | 1,046,491 | 0.995 | 6.94 | 52.33 | 1,046,427 | 1,111,957 |  |
| pico2_rv | mlkem_native | c | ML-KEM-768 | encaps | 150 MHz | 400 | 1,128,919 | 1,122,083 | 1.006 | 7.53 | 56.11 | 1,133,830 | 1,199,324 |  |
| pico2_rv | mlkem_native | c | ML-KEM-768 | decaps | 150 MHz | 400 | 1,385,969 | 1,373,745 | 1.009 | 9.24 | 68.69 | 1,390,880 | 1,456,374 |  |
| pico2_rv | mlkem_native | c | ML-KEM-768 | decaps_invalid | 150 MHz | 399 | 1,385,969 | 1,373,745 | 1.009 | 9.24 | 68.69 | 1,390,892 | 1,456,423 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-768 | keypair | 150 MHz | 400 | 1,250,120 | 1,251,124 | 0.999 | 8.33 | 62.56 | 1,251,379 | 1,268,369 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-768 | encaps | 150 MHz | 400 | 1,420,358 | 1,418,440 | 1.001 | 9.47 | 70.92 | 1,421,617 | 1,438,607 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-768 | decaps | 150 MHz | 400 | 1,677,944 | 1,674,738 | 1.002 | 11.19 | 83.74 | 1,679,203 | 1,696,193 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 150 MHz | 400 | 1,677,944 | 1,674,738 | 1.002 | 11.19 | 83.74 | 1,679,203 | 1,696,193 |  |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | keypair | 110 MHz | 400 | 5,304,086 | 5,164,544 | 1.027 | 48.14 | 257.78 | 5,317,414 | 5,419,364 |  |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | encaps | 110 MHz | 400 | 6,178,630 | 6,021,498 | 1.026 | 56.07 | 300.56 | 6,191,964 | 6,293,716 |  |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | decaps | 110 MHz | 400 | 7,517,490 | 7,336,233 | 1.025 | 68.22 | 366.18 | 7,530,824 | 7,632,682 |  |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | decaps_invalid | 110 MHz | 400 | 7,517,443 | 7,336,232 | 1.025 | 68.22 | 366.18 | 7,530,777 | 7,632,722 |  |
| l552zeq | mlkem_native | c | ML-KEM-1024 | keypair | 110 MHz | 400 | 1,514,381 | 1,507,896 | 1.004 | 13.75 | 75.31 | 1,522,037 | 1,580,425 |  |
| l552zeq | mlkem_native | c | ML-KEM-1024 | encaps | 110 MHz | 400 | 1,652,288 | 1,645,993 | 1.004 | 15.00 | 82.20 | 1,659,946 | 1,718,352 |  |
| l552zeq | mlkem_native | c | ML-KEM-1024 | decaps | 110 MHz | 400 | 1,970,474 | 1,962,130 | 1.004 | 17.89 | 97.99 | 1,978,131 | 2,036,528 |  |
| l552zeq | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 110 MHz | 400 | 1,970,127 | 1,962,090 | 1.004 | 17.88 | 97.99 | 1,977,763 | 2,036,170 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-1024 | keypair | 110 MHz | 400 | 1,854,396 | 1,841,554 | 1.007 | 16.83 | 91.97 | 1,856,309 | 1,871,601 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-1024 | encaps | 110 MHz | 400 | 2,059,892 | 2,044,315 | 1.008 | 18.70 | 102.09 | 2,061,798 | 2,077,100 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-1024 | decaps | 110 MHz | 400 | 2,374,342 | 2,356,292 | 1.008 | 21.55 | 117.67 | 2,376,259 | 2,391,562 |  |
| l552zeq | pqclean | pqclean_c | ML-KEM-1024 | decaps_invalid | 110 MHz | 400 | 2,374,408 | 2,356,320 | 1.008 | 21.55 | 117.68 | 2,376,310 | 2,391,590 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | keypair | 110 MHz | 400 | 1,268,448 | 1,246,684 | 1.017 | 11.51 | 62.20 | 1,270,078 | 1,283,019 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | encaps | 110 MHz | 400 | 1,308,273 | 1,286,446 | 1.017 | 11.87 | 64.18 | 1,309,903 | 1,322,848 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | decaps | 110 MHz | 400 | 1,585,307 | 1,555,289 | 1.019 | 14.39 | 77.59 | 1,586,940 | 1,599,928 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | decaps_invalid | 110 MHz | 400 | 1,584,016 | 1,555,177 | 1.019 | 14.38 | 77.59 | 1,585,654 | 1,598,594 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | keypair | 110 MHz | 400 | 1,655,402 | 1,637,474 | 1.011 | 15.02 | 81.70 | 1,657,494 | 1,674,131 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | encaps | 110 MHz | 400 | 1,743,892 | 1,726,514 | 1.010 | 15.83 | 86.14 | 1,745,986 | 1,762,620 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | decaps | 110 MHz | 400 | 2,122,880 | 2,094,174 | 1.014 | 19.27 | 104.48 | 2,124,979 | 2,141,620 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | decaps_invalid | 110 MHz | 400 | 2,121,718 | 2,094,080 | 1.013 | 19.26 | 104.48 | 2,123,809 | 2,140,441 |  |
| pico2 | mlkem_native | c | ML-KEM-1024 | keypair | 150 MHz | 400 | 1,502,291 | 1,502,288 | 1.000 | 10.02 | 75.11 | 1,509,897 | 1,567,937 |  |
| pico2 | mlkem_native | c | ML-KEM-1024 | encaps | 150 MHz | 400 | 1,640,792 | 1,640,790 | 1.000 | 10.94 | 82.04 | 1,648,396 | 1,706,416 |  |
| pico2 | mlkem_native | c | ML-KEM-1024 | decaps | 150 MHz | 400 | 1,955,771 | 1,955,768 | 1.000 | 13.04 | 97.79 | 1,963,374 | 2,021,393 |  |
| pico2 | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 150 MHz | 400 | 1,955,766 | 1,955,771 | 1.000 | 13.04 | 97.79 | 1,963,374 | 2,021,410 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-1024 | keypair | 150 MHz | 400 | 1,835,063 | 1,835,060 | 1.000 | 12.23 | 91.75 | 1,836,957 | 1,852,141 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-1024 | encaps | 150 MHz | 400 | 2,037,385 | 2,037,381 | 1.000 | 13.58 | 101.87 | 2,039,286 | 2,054,546 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-1024 | decaps | 150 MHz | 400 | 2,351,745 | 2,351,756 | 1.000 | 15.68 | 117.59 | 2,353,645 | 2,368,869 |  |
| pico2 | pqclean | pqclean_c | ML-KEM-1024 | decaps_invalid | 150 MHz | 400 | 2,351,745 | 2,351,744 | 1.000 | 15.68 | 117.59 | 2,353,645 | 2,368,869 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-1024 | keypair | 150 MHz | 400 | 1,561,787 | 1,561,785 | 1.000 | 10.41 | 78.09 | 1,563,246 | 1,575,146 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-1024 | encaps | 150 MHz | 400 | 1,759,784 | 1,759,781 | 1.000 | 11.73 | 87.99 | 1,761,244 | 1,773,184 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-1024 | decaps | 150 MHz | 400 | 2,032,650 | 2,032,649 | 1.000 | 13.55 | 101.63 | 2,034,113 | 2,046,052 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-KEM-1024 | decaps_invalid | 150 MHz | 400 | 2,032,645 | 2,032,650 | 1.000 | 13.55 | 101.63 | 2,034,113 | 2,046,057 |  |
| pico2_rv | mlkem_native | c | ML-KEM-1024 | keypair | 150 MHz | 399 | 1,569,460 | 1,571,558 | 0.999 | 10.46 | 78.58 | 1,577,680 | 1,640,225 |  |
| pico2_rv | mlkem_native | c | ML-KEM-1024 | encaps | 150 MHz | 399 | 1,687,102 | 1,681,104 | 1.004 | 11.25 | 84.06 | 1,695,326 | 1,757,849 |  |
| pico2_rv | mlkem_native | c | ML-KEM-1024 | decaps | 150 MHz | 400 | 2,011,432 | 2,009,236 | 1.001 | 13.41 | 100.47 | 2,019,633 | 2,082,163 |  |
| pico2_rv | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 150 MHz | 400 | 2,011,432 | 2,009,236 | 1.001 | 13.41 | 100.47 | 2,019,633 | 2,082,163 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-1024 | keypair | 150 MHz | 399 | 1,968,127 | 1,960,406 | 1.004 | 13.12 | 98.02 | 1,970,169 | 1,986,719 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-1024 | encaps | 150 MHz | 400 | 2,171,362 | 2,156,012 | 1.007 | 14.47 | 107.81 | 2,173,403 | 2,189,829 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-1024 | decaps | 150 MHz | 400 | 2,496,608 | 2,480,946 | 1.006 | 16.64 | 124.05 | 2,498,649 | 2,515,075 |  |
| pico2_rv | pqclean | pqclean_c | ML-KEM-1024 | decaps_invalid | 150 MHz | 399 | 2,496,612 | 2,480,946 | 1.006 | 16.64 | 124.05 | 2,498,656 | 2,515,138 |  |
| l552zeq | mldsa_native | c | ML-DSA-44 | keypair | 110 MHz | 400 | 2,241,966 | 2,233,079 | 1.004 | 20.35 | 111.52 | 2,236,776 | 2,242,532 |  |
| l552zeq | mldsa_native | c | ML-DSA-44 | sign | 110 MHz | 400 | 5,845,194 | 5,823,820 | 1.004 | 53.06 | 290.85 | 7,181,043 | 20,318,332 | 4.598 (400 / 400) |
| l552zeq | mldsa_native | c | ML-DSA-44 | verify | 110 MHz | 400 | 2,288,650 | 2,280,824 | 1.003 | 20.77 | 113.91 | 2,288,656 | 2,288,817 |  |
| l552zeq | mldsa_native | c | ML-DSA-44 | sign_mu | 110 MHz | 400 | 5,826,519 | 5,806,467 | 1.003 | 52.89 | 289.98 | 7,162,361 | 20,299,654 |  |
| l552zeq | pqclean | pqclean_c | ML-DSA-44 | keypair | 110 MHz | 400 | 2,621,074 | 2,602,660 | 1.007 | 23.79 | 129.98 | 2,628,846 | 2,696,416 |  |
| l552zeq | pqclean | pqclean_c | ML-DSA-44 | sign | 110 MHz | 400 | 6,846,437 | 6,814,696 | 1.005 | 62.14 | 340.33 | 8,766,341 | 25,780,558 | 4.598 (400 / 400) |
| l552zeq | pqclean | pqclean_c | ML-DSA-44 | verify | 110 MHz | 400 | 2,705,373 | 2,688,169 | 1.006 | 24.56 | 134.25 | 2,705,378 | 2,705,739 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | keypair | 110 MHz | 400 | 1,846,032 | 1,822,396 | 1.013 | 16.75 | 90.92 | 1,846,039 | 1,846,551 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign | 110 MHz | 400 | 4,114,784 | 4,059,268 | 1.014 | 37.34 | 202.52 | 5,076,384 | 13,737,820 | 4.598 (400 / 400) |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | verify | 110 MHz | 400 | 1,841,244 | 1,818,350 | 1.013 | 16.71 | 90.72 | 1,841,255 | 1,841,838 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign_mu | 110 MHz | 400 | 4,097,798 | 4,043,827 | 1.013 | 37.19 | 201.75 | 5,059,395 | 13,720,696 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | keypair | 110 MHz | 400 | 2,242,725 | 2,208,154 | 1.016 | 20.35 | 110.17 | 2,242,728 | 2,242,989 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign | 110 MHz | 400 | 4,724,457 | 4,657,180 | 1.014 | 42.88 | 232.35 | 5,850,853 | 15,782,930 | 4.598 (400 / 400) |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | verify | 110 MHz | 400 | 2,207,219 | 2,175,091 | 1.015 | 20.03 | 108.52 | 2,207,204 | 2,207,615 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign_mu | 110 MHz | 400 | 4,703,652 | 4,638,221 | 1.014 | 42.69 | 231.41 | 5,830,090 | 15,762,159 |  |
| pico2 | mldsa_native | c | ML-DSA-44 | keypair | 150 MHz | 400 | 2,223,750 | 2,223,746 | 1.000 | 14.82 | 111.19 | 2,218,577 | 2,224,024 |  |
| pico2 | mldsa_native | c | ML-DSA-44 | sign | 150 MHz | 400 | 5,800,316 | 5,800,326 | 1.000 | 38.67 | 290.01 | 7,123,783 | 20,144,987 | 4.598 (400 / 400) |
| pico2 | mldsa_native | c | ML-DSA-44 | verify | 150 MHz | 400 | 2,271,730 | 2,271,727 | 1.000 | 15.14 | 113.58 | 2,271,732 | 2,271,872 |  |
| pico2 | mldsa_native | c | ML-DSA-44 | sign_mu | 150 MHz | 400 | 5,783,195 | 5,783,212 | 1.000 | 38.55 | 289.16 | 7,106,647 | 20,127,815 |  |
| pico2 | pqclean | pqclean_c | ML-DSA-44 | keypair | 150 MHz | 400 | 2,599,762 | 2,599,767 | 1.000 | 17.33 | 129.99 | 2,607,550 | 2,675,043 |  |
| pico2 | pqclean | pqclean_c | ML-DSA-44 | sign | 150 MHz | 400 | 6,805,816 | 6,805,798 | 1.000 | 45.37 | 340.29 | 8,713,820 | 25,634,393 | 4.598 (400 / 400) |
| pico2 | pqclean | pqclean_c | ML-DSA-44 | verify | 150 MHz | 400 | 2,685,279 | 2,685,282 | 1.000 | 17.90 | 134.26 | 2,685,284 | 2,685,646 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-44 | keypair | 150 MHz | 400 | 1,912,250 | 1,912,251 | 1.000 | 12.75 | 95.61 | 1,917,379 | 1,962,036 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-44 | sign | 150 MHz | 400 | 5,666,664 | 5,666,682 | 1.000 | 37.78 | 283.33 | 7,270,099 | 21,826,160 | 4.598 (400 / 400) |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-44 | verify | 150 MHz | 400 | 2,024,043 | 2,024,046 | 1.000 | 13.49 | 101.20 | 2,024,046 | 2,024,421 |  |
| pico2_rv | mldsa_native | c | ML-DSA-44 | keypair | 150 MHz | 400 | 2,490,157 | 2,489,275 | 1.000 | 16.60 | 124.47 | 2,484,590 | 2,490,676 |  |
| pico2_rv | mldsa_native | c | ML-DSA-44 | sign | 150 MHz | 400 | 7,031,527 | 7,074,403 | 0.994 | 46.87 | 353.73 | 8,650,151 | 24,721,655 | 4.598 (400 / 400) |
| pico2_rv | mldsa_native | c | ML-DSA-44 | verify | 150 MHz | 400 | 2,598,731 | 2,597,680 | 1.000 | 17.32 | 129.89 | 2,598,737 | 2,598,936 |  |
| pico2_rv | mldsa_native | c | ML-DSA-44 | sign_mu | 150 MHz | 400 | 7,013,096 | 7,055,918 | 0.994 | 46.75 | 352.81 | 8,631,720 | 24,703,224 |  |
| pico2_rv | pqclean | pqclean_c | ML-DSA-44 | keypair | 150 MHz | 400 | 2,877,978 | 2,870,190 | 1.003 | 19.19 | 143.52 | 2,885,959 | 2,955,747 |  |
| pico2_rv | pqclean | pqclean_c | ML-DSA-44 | sign | 150 MHz | 400 | 8,506,386 | 8,376,689 | 1.015 | 56.71 | 418.85 | 10,945,699 | 32,902,041 | 4.598 (400 / 400) |
| pico2_rv | pqclean | pqclean_c | ML-DSA-44 | verify | 150 MHz | 400 | 3,068,938 | 3,051,680 | 1.006 | 20.46 | 152.59 | 3,068,940 | 3,069,291 |  |
| l552zeq | mldsa_native | c | ML-DSA-65 | keypair | 110 MHz | 400 | 3,844,000 | 3,835,378 | 1.002 | 34.89 | 191.54 | 3,843,987 | 3,844,891 |  |
| l552zeq | mldsa_native | c | ML-DSA-65 | sign | 110 MHz | 400 | 9,274,474 | 9,251,447 | 1.002 | 84.18 | 462.02 | 11,333,117 | 32,306,774 | 5.370 (400 / 400) |
| l552zeq | mldsa_native | c | ML-DSA-65 | verify | 110 MHz | 400 | 3,808,592 | 3,800,982 | 1.002 | 34.57 | 189.82 | 3,808,597 | 3,808,786 |  |
| l552zeq | mldsa_native | c | ML-DSA-65 | sign_mu | 110 MHz | 400 | 9,256,066 | 9,234,124 | 1.002 | 84.02 | 461.16 | 11,314,725 | 32,288,369 |  |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | keypair | 110 MHz | 400 | 4,610,693 | 4,584,021 | 1.006 | 41.85 | 228.93 | 4,610,658 | 4,611,502 |  |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | sign | 110 MHz | 400 | 11,590,962 | 11,548,247 | 1.004 | 105.21 | 576.73 | 14,148,324 | 41,615,975 | 5.370 (400 / 400) |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | verify | 110 MHz | 400 | 4,565,426 | 4,542,263 | 1.005 | 41.44 | 226.84 | 4,565,423 | 4,565,738 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | keypair | 110 MHz | 400 | 3,169,800 | 3,137,581 | 1.010 | 28.77 | 156.54 | 3,169,759 | 3,171,425 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign | 110 MHz | 400 | 6,561,524 | 6,487,023 | 1.011 | 59.55 | 323.64 | 7,849,420 | 20,791,014 | 5.370 (400 / 400) |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | verify | 110 MHz | 400 | 3,093,777 | 3,064,212 | 1.010 | 28.08 | 152.88 | 3,093,741 | 3,094,814 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign_mu | 110 MHz | 400 | 6,544,441 | 6,471,587 | 1.011 | 59.40 | 322.87 | 7,832,331 | 20,773,911 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | keypair | 110 MHz | 400 | 3,867,700 | 3,815,532 | 1.014 | 35.10 | 190.36 | 3,867,663 | 3,869,219 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign | 110 MHz | 400 | 7,608,776 | 7,510,704 | 1.013 | 69.06 | 374.72 | 9,061,672 | 23,770,334 | 5.370 (400 / 400) |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | verify | 110 MHz | 400 | 3,738,202 | 3,691,494 | 1.013 | 33.93 | 184.17 | 3,738,158 | 3,739,022 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign_mu | 110 MHz | 400 | 7,587,975 | 7,491,668 | 1.013 | 68.87 | 373.77 | 9,040,848 | 23,749,489 |  |
| pico2 | mldsa_native | c | ML-DSA-65 | keypair | 150 MHz | 400 | 3,817,423 | 3,817,422 | 1.000 | 25.45 | 190.87 | 3,817,412 | 3,818,316 |  |
| pico2 | mldsa_native | c | ML-DSA-65 | sign | 150 MHz | 400 | 9,211,694 | 9,211,694 | 1.000 | 61.41 | 460.58 | 11,255,497 | 32,073,546 | 5.370 (400 / 400) |
| pico2 | mldsa_native | c | ML-DSA-65 | verify | 150 MHz | 400 | 3,785,725 | 3,785,726 | 1.000 | 25.24 | 189.28 | 3,785,725 | 3,785,857 |  |
| pico2 | mldsa_native | c | ML-DSA-65 | sign_mu | 150 MHz | 400 | 9,194,586 | 9,194,568 | 1.000 | 61.30 | 459.72 | 11,238,372 | 32,056,419 |  |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | keypair | 150 MHz | 400 | 4,580,148 | 4,580,148 | 1.000 | 30.53 | 229.00 | 4,580,127 | 4,581,014 |  |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | sign | 150 MHz | 400 | 11,539,188 | 11,539,224 | 1.000 | 76.93 | 576.95 | 14,087,572 | 41,459,065 | 5.370 (400 / 400) |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | verify | 150 MHz | 400 | 4,538,602 | 4,538,604 | 1.000 | 30.26 | 226.93 | 4,538,600 | 4,538,903 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-65 | keypair | 150 MHz | 399 | 3,318,740 | 3,318,736 | 1.000 | 22.12 | 165.93 | 3,318,718 | 3,319,608 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-65 | sign | 150 MHz | 400 | 9,588,589 | 9,588,571 | 1.000 | 63.92 | 479.42 | 11,829,412 | 35,917,013 | 5.370 (400 / 400) |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-65 | verify | 150 MHz | 399 | 3,370,572 | 3,370,569 | 1.000 | 22.47 | 168.53 | 3,370,569 | 3,370,867 |  |
| pico2_rv | mldsa_native | c | ML-DSA-65 | keypair | 150 MHz | 400 | 4,249,292 | 4,259,629 | 0.998 | 28.33 | 212.99 | 4,249,277 | 4,250,976 |  |
| pico2_rv | mldsa_native | c | ML-DSA-65 | sign | 150 MHz | 400 | 11,152,208 | 11,205,870 | 0.995 | 74.34 | 560.32 | 13,721,887 | 39,870,422 | 5.370 (400 / 400) |
| pico2_rv | mldsa_native | c | ML-DSA-65 | verify | 150 MHz | 400 | 4,300,049 | 4,305,179 | 0.999 | 28.67 | 215.27 | 4,300,051 | 4,300,202 |  |
| pico2_rv | mldsa_native | c | ML-DSA-65 | sign_mu | 150 MHz | 400 | 11,133,689 | 11,187,398 | 0.995 | 74.22 | 559.39 | 13,703,368 | 39,851,903 |  |
| pico2_rv | pqclean | pqclean_c | ML-DSA-65 | keypair | 150 MHz | 400 | 5,037,418 | 5,029,637 | 1.002 | 33.58 | 251.49 | 5,037,381 | 5,039,079 |  |
| pico2_rv | pqclean | pqclean_c | ML-DSA-65 | sign | 150 MHz | 400 | 14,433,573 | 14,241,250 | 1.014 | 96.22 | 712.09 | 17,805,998 | 54,048,815 | 5.370 (400 / 400) |
| pico2_rv | pqclean | pqclean_c | ML-DSA-65 | verify | 150 MHz | 400 | 5,125,534 | 5,098,745 | 1.005 | 34.17 | 254.95 | 5,125,532 | 5,125,835 |  |
| l552zeq | mldsa_native | c | ML-DSA-87 | keypair | 110 MHz | 400 | 6,557,688 | 6,541,762 | 1.002 | 59.52 | 326.70 | 6,544,047 | 6,558,275 |  |
| l552zeq | mldsa_native | c | ML-DSA-87 | sign | 110 MHz | 400 | 12,403,865 | 12,382,748 | 1.002 | 112.59 | 618.40 | 14,346,241 | 40,137,335 | 3.928 (400 / 400) |
| l552zeq | mldsa_native | c | ML-DSA-87 | verify | 110 MHz | 400 | 6,479,834 | 6,469,223 | 1.002 | 58.82 | 323.08 | 6,479,840 | 6,480,059 |  |
| l552zeq | mldsa_native | c | ML-DSA-87 | sign_mu | 110 MHz | 400 | 12,385,360 | 12,365,468 | 1.002 | 112.42 | 617.54 | 14,327,742 | 40,118,949 |  |
| l552zeq | pqclean | pqclean_c | ML-DSA-87 | keypair | 110 MHz | 400 | 7,826,979 | 7,785,448 | 1.005 | 71.04 | 388.81 | 7,827,700 | 7,902,819 |  |
| l552zeq | pqclean | pqclean_c | ML-DSA-87 | sign | 110 MHz | 400 | 15,148,956 | 15,094,305 | 1.004 | 137.51 | 753.82 | 17,615,803 | 49,937,380 | 3.928 (400 / 400) |
| l552zeq | pqclean | pqclean_c | ML-DSA-87 | verify | 110 MHz | 400 | 7,846,386 | 7,809,811 | 1.005 | 71.22 | 390.03 | 7,846,391 | 7,846,770 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | keypair | 110 MHz | 400 | 5,415,806 | 5,369,876 | 1.009 | 49.15 | 267.91 | 5,415,790 | 5,416,831 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign | 110 MHz | 400 | 8,915,462 | 8,839,690 | 1.009 | 80.91 | 441.02 | 10,071,234 | 24,795,603 | 3.928 (400 / 400) |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | verify | 110 MHz | 400 | 5,320,344 | 5,278,914 | 1.008 | 48.29 | 263.37 | 5,320,336 | 5,321,610 |  |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign_mu | 110 MHz | 400 | 8,898,472 | 8,824,222 | 1.008 | 80.76 | 440.25 | 10,054,259 | 24,778,637 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | keypair | 110 MHz | 400 | 6,646,758 | 6,563,820 | 1.013 | 60.32 | 327.48 | 6,646,748 | 6,647,135 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign | 110 MHz | 400 | 10,455,500 | 10,342,967 | 1.011 | 94.89 | 516.02 | 11,763,860 | 28,473,432 | 3.928 (400 / 400) |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | verify | 110 MHz | 400 | 6,473,224 | 6,400,297 | 1.011 | 58.75 | 319.32 | 6,473,178 | 6,474,031 |  |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign_mu | 110 MHz | 400 | 10,434,856 | 10,323,971 | 1.011 | 94.70 | 515.07 | 11,743,209 | 28,452,792 |  |
| pico2 | mldsa_native | c | ML-DSA-87 | keypair | 150 MHz | 400 | 6,510,682 | 6,510,684 | 1.000 | 43.40 | 325.53 | 6,497,124 | 6,511,129 |  |
| pico2 | mldsa_native | c | ML-DSA-87 | sign | 150 MHz | 400 | 12,326,666 | 12,326,628 | 1.000 | 82.18 | 616.32 | 14,256,655 | 39,883,194 | 3.928 (400 / 400) |
| pico2 | mldsa_native | c | ML-DSA-87 | verify | 150 MHz | 400 | 6,442,271 | 6,442,268 | 1.000 | 42.95 | 322.11 | 6,442,275 | 6,442,463 |  |
| pico2 | mldsa_native | c | ML-DSA-87 | sign_mu | 150 MHz | 400 | 12,309,595 | 12,309,614 | 1.000 | 82.06 | 615.47 | 14,239,606 | 39,866,104 |  |
| pico2 | pqclean | pqclean_c | ML-DSA-87 | keypair | 150 MHz | 400 | 7,779,869 | 7,779,864 | 1.000 | 51.87 | 388.99 | 7,780,584 | 7,855,468 |  |
| pico2 | pqclean | pqclean_c | ML-DSA-87 | sign | 150 MHz | 400 | 15,083,902 | 15,083,920 | 1.000 | 100.56 | 754.19 | 17,542,996 | 49,763,213 | 3.928 (400 / 400) |
| pico2 | pqclean | pqclean_c | ML-DSA-87 | verify | 150 MHz | 400 | 7,804,717 | 7,804,717 | 1.000 | 52.03 | 390.23 | 7,804,730 | 7,805,124 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-87 | keypair | 150 MHz | 400 | 5,584,613 | 5,584,616 | 1.000 | 37.23 | 279.23 | 5,585,082 | 5,634,720 |  |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-87 | sign | 150 MHz | 400 | 12,210,134 | 12,210,134 | 1.000 | 81.40 | 610.50 | 14,385,059 | 42,906,610 | 3.928 (400 / 400) |
| pico2 | pqclean | pqclean_m4keccak | ML-DSA-87 | verify | 150 MHz | 400 | 5,699,120 | 5,699,124 | 1.000 | 37.99 | 284.95 | 5,699,131 | 5,699,488 |  |
| pico2_rv | mldsa_native | c | ML-DSA-87 | keypair | 150 MHz | 400 | 7,184,131 | 7,196,588 | 0.998 | 47.89 | 359.84 | 7,169,522 | 7,184,896 |  |
| pico2_rv | mldsa_native | c | ML-DSA-87 | sign | 150 MHz | 400 | 14,621,626 | 14,685,433 | 0.996 | 97.47 | 734.30 | 17,026,634 | 48,974,938 | 3.928 (400 / 400) |
| pico2_rv | mldsa_native | c | ML-DSA-87 | verify | 150 MHz | 400 | 7,233,172 | 7,239,228 | 0.999 | 48.22 | 361.98 | 7,233,179 | 7,233,400 |  |
| pico2_rv | mldsa_native | c | ML-DSA-87 | sign_mu | 150 MHz | 400 | 14,603,158 | 14,667,061 | 0.996 | 97.35 | 733.38 | 17,008,165 | 48,956,470 |  |
| pico2_rv | pqclean | pqclean_c | ML-DSA-87 | keypair | 150 MHz | 400 | 8,471,324 | 8,485,446 | 0.998 | 56.47 | 424.29 | 8,472,038 | 8,549,557 |  |
| pico2_rv | pqclean | pqclean_c | ML-DSA-87 | sign | 150 MHz | 400 | 18,386,870 | 18,351,287 | 1.002 | 122.57 | 917.60 | 21,662,100 | 64,590,705 | 3.928 (400 / 400) |
| pico2_rv | pqclean | pqclean_c | ML-DSA-87 | verify | 150 MHz | 400 | 8,676,944 | 8,686,761 | 0.999 | 57.84 | 434.36 | 8,676,953 | 8,677,341 |  |

**Keccak share: (pqclean_c − pqclean_m4keccak) / pqclean_c, by median**

- l4r5zi ML-KEM-512: keypair 28.3% / encaps 24.4% / decaps 21.9% / decaps_invalid 21.9%
- l4r5zi ML-KEM-768: keypair 27.5% / encaps 25.1% / decaps 23.0% / decaps_invalid 23.0%
- l4r5zi ML-KEM-1024: keypair 28.0% / encaps 26.1% / decaps 24.4% / decaps_invalid 24.4%
- l4r5zi ML-DSA-44: keypair 39.6% / sign 24.6% / verify 36.5%
- l4r5zi ML-DSA-65: keypair 41.2% / sign 24.9% / verify 38.2%
- l4r5zi ML-DSA-87: keypair 42.1% / sign 28.1% / verify 40.0%
- pico2 ML-KEM-512: keypair 15.5% / encaps 12.9% / decaps 12.5% / decaps_invalid 12.5%
- pico2 ML-KEM-768: keypair 14.7% / encaps 13.1% / decaps 12.9% / decaps_invalid 12.9%
- pico2 ML-KEM-1024: keypair 14.9% / encaps 13.6% / decaps 13.6% / decaps_invalid 13.6%
- pico2 ML-DSA-44: keypair 26.4% / sign 16.7% / verify 24.6%
- pico2 ML-DSA-65: keypair 27.5% / sign 16.9% / verify 25.7%
- pico2 ML-DSA-87: keypair 28.2% / sign 19.1% / verify 27.0%

**Energy per operation (PPK2 source meter, MCU supply only; median)**

Total = sum of I·V·dt over the trigger pulse; dynamic = total − idle current × V × pulse width. The summary CSV's `energy_mj_ref` / `energy_mj_nominal` are the totals at 20 / 110 MHz.

V is the supply used for I·V·dt: `vrefint` = the MCU's own boot measurement, `setpoint` = the PPK2's 3.300 V (runs before the measurement existed; the ST-LINK read 3.258-3.261 V, so these energies may read up to 1.2 % high).

| board | lib | impl | alg | op | clock | n | median ms | total mJ (min–max) | dynamic mJ | nJ/cycle | idle mA | V | V source |
| --- | --- | --- | --- | --- | --: | --: | --: | --: | --: | --: | --: | --: | --- |
| l552zeq | mlkem_native | c | ML-KEM-512 | keypair | 20 MHz | 100 | 30.653 | 0.3112 (0.3079–0.3170) | 0.0295 | 0.507 | 2.787 | 3.299 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-512 | keypair | 110 MHz | 100 | 5.628 | 0.2621 (0.2615–0.2636) | 0.0412 | 0.423 | 11.781 | 3.331 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-512 | encaps | 20 MHz | 100 | 35.642 | 0.3563 (0.3529–0.3605) | 0.0287 | 0.499 | 2.787 | 3.299 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-512 | encaps | 110 MHz | 100 | 6.543 | 0.2967 (0.2937–0.2978) | 0.0398 | 0.412 | 11.781 | 3.331 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-512 | decaps | 20 MHz | 100 | 44.678 | 0.4465 (0.4421–0.4516) | 0.0358 | 0.499 | 2.787 | 3.299 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-512 | decaps | 110 MHz | 100 | 8.205 | 0.3724 (0.3714–0.3737) | 0.0502 | 0.412 | 11.781 | 3.331 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-512 | decaps_invalid | 20 MHz | 100 | 44.676 | 0.4465 (0.4459–0.4518) | 0.0358 | 0.499 | 2.787 | 3.299 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-512 | decaps_invalid | 110 MHz | 100 | 8.202 | 0.3722 (0.3714–0.3735) | 0.0502 | 0.412 | 11.781 | 3.331 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | keypair | 20 MHz | 100 | 25.030 | 0.2325 (0.2321–0.2351) | 0.0046 | 0.463 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | keypair | 110 MHz | 100 | 4.661 | 0.1903 (0.1895–0.1909) | 0.0077 | 0.371 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | encaps | 20 MHz | 100 | 25.255 | 0.2340 (0.2336–0.2363) | 0.0040 | 0.462 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | encaps | 110 MHz | 100 | 4.706 | 0.1912 (0.1907–0.1921) | 0.0070 | 0.369 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | decaps | 20 MHz | 100 | 32.583 | 0.3019 (0.3013–0.3048) | 0.0052 | 0.462 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | decaps | 110 MHz | 100 | 6.112 | 0.2475 (0.2467–0.2484) | 0.0082 | 0.368 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | decaps_invalid | 20 MHz | 100 | 32.578 | 0.3018 (0.3012–0.3047) | 0.0051 | 0.462 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-512 | decaps_invalid | 110 MHz | 100 | 6.100 | 0.2472 (0.2465–0.2479) | 0.0084 | 0.368 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | keypair | 20 MHz | 100 | 32.175 | 0.3230 (0.3222–0.3255) | 0.0289 | 0.501 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | keypair | 110 MHz | 100 | 5.976 | 0.2667 (0.2660–0.2677) | 0.0319 | 0.405 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | encaps | 20 MHz | 100 | 33.557 | 0.3343 (0.3335–0.3366) | 0.0277 | 0.497 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | encaps | 110 MHz | 100 | 6.226 | 0.2754 (0.2746–0.2760) | 0.0307 | 0.401 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | decaps | 20 MHz | 100 | 43.554 | 0.4326 (0.4316–0.4355) | 0.0347 | 0.496 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | decaps | 110 MHz | 100 | 8.144 | 0.3578 (0.3569–0.3588) | 0.0377 | 0.399 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | decaps_invalid | 20 MHz | 100 | 43.549 | 0.4326 (0.4316–0.4354) | 0.0347 | 0.496 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-512 | decaps_invalid | 110 MHz | 100 | 8.133 | 0.3574 (0.3565–0.3583) | 0.0378 | 0.399 | 11.799 | 3.329 | vrefint |
| pico2 | mlkem_native | c | ML-KEM-512 | keypair | 20 MHz | 100 | 30.561 | 0.4745 (0.4738–0.4751) | 0.0146 | 0.776 | 4.560 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-512 | keypair | 150 MHz | 100 | 4.075 | 0.2444 (0.2436–0.2449) | 0.0109 | 0.400 | 17.356 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-512 | encaps | 20 MHz | 100 | 35.555 | 0.5497 (0.5491–0.5502) | 0.0146 | 0.773 | 4.560 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-512 | encaps | 150 MHz | 100 | 4.741 | 0.2824 (0.2818–0.2832) | 0.0109 | 0.397 | 17.356 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-512 | decaps | 20 MHz | 100 | 44.566 | 0.6902 (0.6895–0.6908) | 0.0194 | 0.774 | 4.560 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-512 | decaps | 150 MHz | 100 | 5.943 | 0.3548 (0.3541–0.3557) | 0.0144 | 0.398 | 17.356 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-512 | decaps_invalid | 20 MHz | 100 | 44.566 | 0.6902 (0.6892–0.6908) | 0.0194 | 0.774 | 4.560 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-512 | decaps_invalid | 150 MHz | 100 | 5.943 | 0.3548 (0.3542–0.3558) | 0.0145 | 0.398 | 17.356 | 3.300 | setpoint |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | keypair | 20 MHz | 100 | 165.424 | 1.6200 (1.6089–1.6626) | 0.0829 | 0.489 | 2.807 | 3.311 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | keypair | 110 MHz | 100 | 30.708 | 1.3358 (1.3240–1.3733) | 0.1111 | 0.395 | 11.975 | 3.330 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | encaps | 20 MHz | 100 | 201.073 | 1.9601 (1.9543–2.0035) | 0.0917 | 0.487 | 2.807 | 3.311 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | encaps | 110 MHz | 100 | 37.321 | 1.6112 (1.6092–1.6487) | 0.1226 | 0.392 | 11.975 | 3.330 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | decaps | 20 MHz | 100 | 253.898 | 2.4778 (2.4635–2.5215) | 0.1185 | 0.487 | 2.807 | 3.311 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | decaps | 110 MHz | 100 | 47.207 | 2.0422 (2.0254–2.0796) | 0.1592 | 0.393 | 11.975 | 3.330 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | decaps_invalid | 20 MHz | 100 | 253.898 | 2.4774 (2.4558–2.5203) | 0.1179 | 0.487 | 2.807 | 3.311 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-768 | decaps_invalid | 110 MHz | 100 | 47.207 | 2.0421 (2.0252–2.0794) | 0.1593 | 0.393 | 11.975 | 3.330 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-768 | keypair | 20 MHz | 100 | 50.038 | 0.5094 (0.5040–0.5447) | 0.0488 | 0.508 | 2.790 | 3.301 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-768 | keypair | 110 MHz | 100 | 9.182 | 0.4282 (0.4274–0.4582) | 0.0682 | 0.423 | 11.784 | 3.328 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-768 | encaps | 20 MHz | 100 | 55.190 | 0.5627 (0.5572–0.5990) | 0.0546 | 0.509 | 2.790 | 3.301 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-768 | encaps | 110 MHz | 100 | 10.120 | 0.4688 (0.4681–0.4994) | 0.0722 | 0.421 | 11.784 | 3.328 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-768 | decaps | 20 MHz | 100 | 67.519 | 0.6887 (0.6872–0.7248) | 0.0671 | 0.509 | 2.790 | 3.301 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-768 | decaps | 110 MHz | 100 | 12.388 | 0.5749 (0.5681–0.6047) | 0.0893 | 0.421 | 11.784 | 3.328 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-768 | decaps_invalid | 20 MHz | 100 | 67.514 | 0.6886 (0.6871–0.7250) | 0.0670 | 0.509 | 2.790 | 3.301 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-768 | decaps_invalid | 110 MHz | 100 | 12.380 | 0.5747 (0.5690–0.6052) | 0.0893 | 0.421 | 11.784 | 3.328 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | keypair | 20 MHz | 100 | 58.434 | 0.5866 (0.5857–0.5984) | 0.0535 | 0.501 | 2.763 | 3.303 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | keypair | 110 MHz | 100 | 10.736 | 0.4844 (0.4794–0.4926) | 0.0533 | 0.410 | 12.074 | 3.328 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | encaps | 20 MHz | 100 | 67.041 | 0.6630 (0.6572–0.6733) | 0.0514 | 0.494 | 2.763 | 3.303 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | encaps | 110 MHz | 100 | 12.295 | 0.5461 (0.5407–0.5545) | 0.0523 | 0.403 | 12.074 | 3.328 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | decaps | 20 MHz | 100 | 79.408 | 0.7766 (0.7713–0.7872) | 0.0521 | 0.488 | 2.763 | 3.303 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | decaps | 110 MHz | 100 | 14.561 | 0.6338 (0.6281–0.6415) | 0.0490 | 0.395 | 12.074 | 3.328 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 20 MHz | 100 | 79.411 | 0.7764 (0.7743–0.7870) | 0.0519 | 0.488 | 2.763 | 3.303 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 110 MHz | 100 | 14.564 | 0.6339 (0.6325–0.6421) | 0.0490 | 0.395 | 12.074 | 3.328 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | keypair | 20 MHz | 100 | 39.749 | 0.3691 (0.3685–0.3763) | 0.0072 | 0.463 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | keypair | 110 MHz | 100 | 7.383 | 0.3017 (0.3010–0.3076) | 0.0124 | 0.371 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | encaps | 20 MHz | 100 | 41.416 | 0.3837 (0.3830–0.3907) | 0.0066 | 0.462 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | encaps | 110 MHz | 100 | 7.684 | 0.3129 (0.3123–0.3185) | 0.0118 | 0.370 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | decaps | 20 MHz | 100 | 51.792 | 0.4796 (0.4787–0.4866) | 0.0080 | 0.462 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | decaps | 110 MHz | 100 | 9.645 | 0.3918 (0.3910–0.3980) | 0.0139 | 0.369 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | decaps_invalid | 20 MHz | 100 | 51.787 | 0.4794 (0.4785–0.4862) | 0.0079 | 0.462 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-768 | decaps_invalid | 110 MHz | 100 | 9.633 | 0.3915 (0.3905–0.3973) | 0.0141 | 0.369 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | keypair | 20 MHz | 100 | 52.012 | 0.5211 (0.5204–0.5306) | 0.0459 | 0.500 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | keypair | 110 MHz | 100 | 9.594 | 0.4292 (0.4281–0.4369) | 0.0522 | 0.406 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | encaps | 20 MHz | 100 | 55.667 | 0.5559 (0.5550–0.5656) | 0.0473 | 0.498 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | encaps | 110 MHz | 100 | 10.252 | 0.4569 (0.4560–0.4651) | 0.0541 | 0.404 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | decaps | 20 MHz | 100 | 69.844 | 0.6954 (0.6946–0.7051) | 0.0573 | 0.497 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | decaps | 110 MHz | 100 | 12.932 | 0.5731 (0.5720–0.5808) | 0.0650 | 0.402 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | decaps_invalid | 20 MHz | 100 | 69.839 | 0.6954 (0.6944–0.7051) | 0.0572 | 0.497 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-768 | decaps_invalid | 110 MHz | 100 | 12.921 | 0.5727 (0.5717–0.5810) | 0.0651 | 0.402 | 11.799 | 3.329 | vrefint |
| pico2 | mlkem_native | c | ML-KEM-768 | keypair | 20 MHz | 100 | 49.864 | 0.7740 (0.7730–0.8257) | 0.0247 | 0.776 | 4.553 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-768 | keypair | 150 MHz | 100 | 6.649 | 0.3996 (0.3986–0.4265) | 0.0187 | 0.401 | 17.359 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-768 | encaps | 20 MHz | 100 | 55.031 | 0.8530 (0.8521–0.9045) | 0.0260 | 0.775 | 4.553 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-768 | encaps | 150 MHz | 100 | 7.339 | 0.4396 (0.4386–0.4667) | 0.0192 | 0.399 | 17.359 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-768 | decaps | 20 MHz | 100 | 67.318 | 1.0436 (1.0425–1.0951) | 0.0320 | 0.775 | 4.553 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-768 | decaps | 150 MHz | 100 | 8.977 | 0.5381 (0.5371–0.5648) | 0.0238 | 0.400 | 17.359 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-768 | decaps_invalid | 20 MHz | 100 | 67.318 | 1.0444 (1.0434–1.0959) | 0.0329 | 0.776 | 4.553 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-768 | decaps_invalid | 150 MHz | 100 | 8.977 | 0.5384 (0.5376–0.5660) | 0.0242 | 0.400 | 17.359 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | keypair | 20 MHz | 100 | 58.345 | 0.9010 (0.9002–0.9147) | 0.0221 | 0.772 | 4.564 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | keypair | 150 MHz | 100 | 7.773 | 0.4626 (0.4619–0.4699) | 0.0201 | 0.397 | 17.256 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | encaps | 20 MHz | 100 | 66.951 | 1.0306 (1.0296–1.0442) | 0.0220 | 0.770 | 4.564 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | encaps | 150 MHz | 100 | 8.921 | 0.5284 (0.5275–0.5355) | 0.0204 | 0.395 | 17.256 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | decaps | 20 MHz | 100 | 79.359 | 1.2182 (1.2168–1.2318) | 0.0228 | 0.767 | 4.564 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | decaps | 150 MHz | 100 | 10.584 | 0.6242 (0.6234–0.6309) | 0.0215 | 0.393 | 17.256 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 20 MHz | 100 | 79.359 | 1.2182 (1.2172–1.2317) | 0.0228 | 0.767 | 4.564 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-KEM-768 | decaps_invalid | 150 MHz | 100 | 10.584 | 0.6242 (0.6232–0.6319) | 0.0215 | 0.393 | 17.256 | 3.300 | setpoint |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | keypair | 20 MHz | 100 | 257.790 | 2.5305 (2.5110–2.5896) | 0.1386 | 0.490 | 2.797 | 3.317 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | keypair | 110 MHz | 100 | 48.147 | 2.1067 (2.1023–2.1561) | 0.1877 | 0.397 | 11.969 | 3.330 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | encaps | 20 MHz | 100 | 300.565 | 2.9418 (2.9340–3.0003) | 0.1530 | 0.489 | 2.797 | 3.317 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | encaps | 110 MHz | 100 | 56.084 | 2.4395 (2.4187–2.4867) | 0.2038 | 0.395 | 11.969 | 3.330 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | decaps | 20 MHz | 100 | 366.190 | 3.5837 (3.5765–3.6425) | 0.1862 | 0.488 | 2.797 | 3.317 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | decaps | 110 MHz | 100 | 68.237 | 2.9684 (2.9628–3.0175) | 0.2485 | 0.395 | 11.969 | 3.330 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | decaps_invalid | 20 MHz | 100 | 366.190 | 3.5839 (3.5555–3.6427) | 0.1861 | 0.489 | 2.797 | 3.317 | vrefint |
| l552zeq | libcrux | libcrux_os | ML-KEM-1024 | decaps_invalid | 110 MHz | 100 | 68.237 | 2.9707 (2.9647–3.0181) | 0.2510 | 0.395 | 11.969 | 3.330 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-1024 | keypair | 20 MHz | 100 | 75.306 | 0.7764 (0.7703–0.8143) | 0.0841 | 0.515 | 2.788 | 3.299 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-1024 | keypair | 110 MHz | 100 | 13.747 | 0.6527 (0.6458–0.6827) | 0.1134 | 0.431 | 11.776 | 3.331 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-1024 | encaps | 20 MHz | 100 | 82.202 | 0.8357 (0.8280–0.8736) | 0.0800 | 0.508 | 2.788 | 3.299 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-1024 | encaps | 110 MHz | 100 | 14.999 | 0.6971 (0.6888–0.7276) | 0.1088 | 0.422 | 11.776 | 3.331 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-1024 | decaps | 20 MHz | 100 | 97.990 | 0.9990 (0.9899–1.0374) | 0.0982 | 0.509 | 2.788 | 3.299 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-1024 | decaps | 110 MHz | 100 | 17.887 | 0.8343 (0.8252–0.8649) | 0.1326 | 0.423 | 11.776 | 3.331 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 20 MHz | 100 | 97.988 | 0.9991 (0.9974–1.0374) | 0.0983 | 0.509 | 2.788 | 3.299 | vrefint |
| l552zeq | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 110 MHz | 100 | 17.884 | 0.8340 (0.8325–0.8638) | 0.1326 | 0.423 | 11.776 | 3.331 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | keypair | 20 MHz | 100 | 62.183 | 0.5773 (0.5764–0.5844) | 0.0115 | 0.463 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | keypair | 110 MHz | 100 | 11.512 | 0.4712 (0.4703–0.4775) | 0.0201 | 0.372 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | encaps | 20 MHz | 100 | 64.165 | 0.5948 (0.5939–0.6020) | 0.0110 | 0.463 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | encaps | 110 MHz | 100 | 11.873 | 0.4846 (0.4834–0.4906) | 0.0194 | 0.370 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | decaps | 20 MHz | 100 | 77.576 | 0.7190 (0.7182–0.7262) | 0.0131 | 0.462 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | decaps | 110 MHz | 100 | 14.387 | 0.5865 (0.5854–0.5923) | 0.0227 | 0.370 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | decaps_invalid | 20 MHz | 100 | 77.571 | 0.7188 (0.7180–0.7260) | 0.0130 | 0.462 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-KEM-1024 | decaps_invalid | 110 MHz | 100 | 14.376 | 0.5860 (0.5847–0.5916) | 0.0226 | 0.370 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | keypair | 20 MHz | 100 | 81.694 | 0.8195 (0.8178–0.8294) | 0.0734 | 0.500 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | keypair | 110 MHz | 100 | 15.013 | 0.6746 (0.6732–0.6827) | 0.0848 | 0.408 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | encaps | 20 MHz | 100 | 86.135 | 0.8621 (0.8605–0.8723) | 0.0753 | 0.499 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | encaps | 110 MHz | 100 | 15.816 | 0.7087 (0.7069–0.7167) | 0.0872 | 0.407 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | decaps | 20 MHz | 100 | 104.478 | 1.0435 (1.0411–1.0534) | 0.0891 | 0.498 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | decaps | 110 MHz | 100 | 19.255 | 0.8596 (0.8578–0.8679) | 0.1030 | 0.405 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | decaps_invalid | 20 MHz | 100 | 104.472 | 1.0435 (1.0414–1.0535) | 0.0891 | 0.498 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-KEM-1024 | decaps_invalid | 110 MHz | 100 | 19.244 | 0.8589 (0.8575–0.8675) | 0.1029 | 0.405 | 11.799 | 3.329 | vrefint |
| pico2 | mlkem_native | c | ML-KEM-1024 | keypair | 20 MHz | 100 | 75.106 | 1.1679 (1.1665–1.2200) | 0.0378 | 0.777 | 4.559 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-1024 | keypair | 150 MHz | 100 | 10.016 | 0.6033 (0.6022–0.6305) | 0.0289 | 0.402 | 17.380 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-1024 | encaps | 20 MHz | 100 | 82.028 | 1.2719 (1.2706–1.3244) | 0.0377 | 0.775 | 4.559 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-1024 | encaps | 150 MHz | 100 | 10.939 | 0.6564 (0.6552–0.6837) | 0.0290 | 0.400 | 17.380 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-1024 | decaps | 20 MHz | 100 | 97.775 | 1.5182 (1.5166–1.5707) | 0.0470 | 0.776 | 4.559 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-1024 | decaps | 150 MHz | 100 | 13.038 | 0.7834 (0.7823–0.8107) | 0.0356 | 0.401 | 17.380 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 20 MHz | 100 | 97.776 | 1.5182 (1.5166–1.5705) | 0.0471 | 0.776 | 4.559 | 3.300 | setpoint |
| pico2 | mlkem_native | c | ML-KEM-1024 | decaps_invalid | 150 MHz | 100 | 13.038 | 0.7834 (0.7824–0.8108) | 0.0356 | 0.401 | 17.380 | 3.300 | setpoint |
| l552zeq | mldsa_native | c | ML-DSA-44 | keypair | 20 MHz | 100 | 111.521 | 1.1454 (1.1104–1.1646) | 0.1047 | 0.513 | 2.828 | 3.301 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-44 | keypair | 110 MHz | 100 | 20.349 | 0.9500 (0.9208–0.9566) | 0.1372 | 0.424 | 11.998 | 3.329 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-44 | sign | 20 MHz | 100 | 280.158 | 2.8037 (1.6649–10.9068) | 0.1937 | 0.500 | 2.828 | 3.301 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-44 | sign | 110 MHz | 100 | 51.102 | 2.3177 (1.3742–9.0025) | 0.2767 | 0.412 | 11.998 | 3.329 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-44 | verify | 20 MHz | 100 | 113.905 | 1.1679 (1.1569–1.1776) | 0.1050 | 0.512 | 2.828 | 3.301 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-44 | verify | 110 MHz | 100 | 20.773 | 0.9674 (0.9566–0.9696) | 0.1376 | 0.423 | 11.998 | 3.329 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-44 | sign_mu | 20 MHz | 100 | 279.289 | 2.7977 (1.6538–10.9260) | 0.1931 | 0.500 | 2.828 | 3.301 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-44 | sign_mu | 110 MHz | 100 | 50.935 | 2.3103 (1.3674–9.0155) | 0.2770 | 0.412 | 11.998 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | keypair | 20 MHz | 100 | 90.916 | 0.8559 (0.8542–0.8578) | 0.0282 | 0.470 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | keypair | 110 MHz | 100 | 16.754 | 0.6996 (0.6982–0.7009) | 0.0430 | 0.379 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign | 20 MHz | 100 | 193.528 | 1.8373 (1.1572–6.6586) | 0.0754 | 0.474 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign | 110 MHz | 100 | 35.694 | 1.5002 (0.9426–5.4470) | 0.1011 | 0.381 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | verify | 20 MHz | 100 | 90.713 | 0.8542 (0.8528–0.8553) | 0.0283 | 0.470 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | verify | 110 MHz | 100 | 16.711 | 0.6964 (0.6949–0.6980) | 0.0416 | 0.378 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign_mu | 20 MHz | 100 | 192.757 | 1.8283 (1.1481–6.6466) | 0.0733 | 0.473 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-44 | sign_mu | 110 MHz | 100 | 35.540 | 1.4917 (0.9356–5.4374) | 0.0996 | 0.381 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | keypair | 20 MHz | 100 | 110.170 | 1.1264 (1.1255–1.1281) | 0.1199 | 0.510 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | keypair | 110 MHz | 100 | 20.339 | 0.9318 (0.9300–0.9332) | 0.1326 | 0.416 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign | 20 MHz | 100 | 223.373 | 2.2573 (1.4354–8.1355) | 0.2157 | 0.504 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign | 110 MHz | 100 | 41.228 | 1.8630 (1.1827–6.7191) | 0.2417 | 0.410 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | verify | 20 MHz | 100 | 108.522 | 1.1050 (1.1039–1.1067) | 0.1136 | 0.508 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | verify | 110 MHz | 100 | 20.016 | 0.9127 (0.9105–0.9140) | 0.1263 | 0.414 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign_mu | 20 MHz | 100 | 222.423 | 2.2470 (1.4261–8.1225) | 0.2146 | 0.504 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-44 | sign_mu | 110 MHz | 100 | 41.038 | 1.8527 (1.1740–6.7070) | 0.2403 | 0.410 | 11.799 | 3.329 | vrefint |
| pico2 | mldsa_native | c | ML-DSA-44 | keypair | 20 MHz | 100 | 111.175 | 1.7296 (1.6779–1.7309) | 0.0564 | 0.778 | 4.560 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-44 | keypair | 150 MHz | 100 | 14.825 | 0.8936 (0.8665–0.8948) | 0.0441 | 0.402 | 17.365 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-44 | sign | 20 MHz | 100 | 279.339 | 4.3087 (2.5447–16.8133) | 0.1047 | 0.771 | 4.560 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-44 | sign | 150 MHz | 100 | 37.250 | 2.2134 (1.3088–8.6311) | 0.0797 | 0.396 | 17.365 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-44 | verify | 20 MHz | 100 | 113.573 | 1.7659 (1.7638–1.7671) | 0.0566 | 0.777 | 4.560 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-44 | verify | 150 MHz | 100 | 15.145 | 0.9114 (0.9102–0.9130) | 0.0436 | 0.401 | 17.365 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-44 | sign_mu | 20 MHz | 100 | 278.482 | 4.2920 (2.5304–16.7789) | 0.1010 | 0.771 | 4.560 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-44 | sign_mu | 150 MHz | 100 | 37.136 | 2.2052 (1.3006–8.6068) | 0.0770 | 0.396 | 17.365 | 3.300 | setpoint |
| l552zeq | mldsa_native | c | ML-DSA-65 | keypair | 20 MHz | 100 | 191.544 | 1.9786 (1.9584–2.0131) | 0.1925 | 0.516 | 2.827 | 3.300 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-65 | keypair | 110 MHz | 100 | 34.891 | 1.6443 (1.6254–1.6555) | 0.2513 | 0.428 | 11.996 | 3.328 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-65 | sign | 20 MHz | 100 | 425.934 | 4.2568 (2.5720–15.3473) | 0.2859 | 0.499 | 2.827 | 3.300 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-65 | sign | 110 MHz | 100 | 77.590 | 3.5159 (2.1209–12.6592) | 0.4181 | 0.411 | 11.996 | 3.328 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-65 | verify | 20 MHz | 100 | 189.824 | 1.9502 (1.9318–1.9657) | 0.1799 | 0.513 | 2.827 | 3.300 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-65 | verify | 110 MHz | 100 | 34.570 | 1.6180 (1.5996–1.6213) | 0.2378 | 0.425 | 11.996 | 3.328 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-65 | sign_mu | 20 MHz | 100 | 425.069 | 4.2331 (2.5693–15.3143) | 0.2694 | 0.497 | 2.827 | 3.300 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-65 | sign_mu | 110 MHz | 100 | 77.422 | 3.4935 (2.1204–12.6517) | 0.4023 | 0.410 | 11.996 | 3.328 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | keypair | 20 MHz | 100 | 228.888 | 2.3346 (2.3315–2.3387) | 0.2468 | 0.509 | 2.763 | 3.303 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | keypair | 110 MHz | 100 | 41.786 | 1.9281 (1.9023–1.9306) | 0.2500 | 0.419 | 12.074 | 3.328 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | sign | 20 MHz | 100 | 502.021 | 5.1183 (3.0894–20.1090) | 0.5402 | 0.509 | 2.763 | 3.303 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | sign | 110 MHz | 100 | 91.584 | 4.2348 (2.5560–16.6596) | 0.5575 | 0.420 | 12.074 | 3.328 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | verify | 20 MHz | 100 | 226.810 | 2.3338 (2.3090–2.3374) | 0.2652 | 0.514 | 2.763 | 3.303 | vrefint |
| l552zeq | pqclean | pqclean_c | ML-DSA-65 | verify | 110 MHz | 100 | 41.385 | 1.9315 (1.9279–1.9355) | 0.2695 | 0.424 | 12.074 | 3.328 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | keypair | 20 MHz | 100 | 156.531 | 1.4716 (1.4679–1.4761) | 0.0464 | 0.469 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | keypair | 110 MHz | 100 | 28.768 | 1.2008 (1.1987–1.2036) | 0.0732 | 0.379 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign | 20 MHz | 100 | 292.188 | 2.7710 (1.8399–9.2657) | 0.1128 | 0.473 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign | 110 MHz | 100 | 53.721 | 2.2635 (1.4989–7.5852) | 0.1578 | 0.382 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | verify | 20 MHz | 100 | 152.868 | 1.4378 (1.4347–1.4411) | 0.0462 | 0.469 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | verify | 110 MHz | 100 | 28.078 | 1.1711 (1.1692–1.1734) | 0.0706 | 0.379 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign_mu | 20 MHz | 100 | 291.414 | 2.7600 (1.8310–9.2544) | 0.1095 | 0.473 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-65 | sign_mu | 110 MHz | 100 | 53.566 | 2.2544 (1.4894–7.5720) | 0.1547 | 0.382 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | keypair | 20 MHz | 100 | 190.374 | 1.9477 (1.9449–1.9515) | 0.2086 | 0.510 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | keypair | 110 MHz | 100 | 35.073 | 1.6096 (1.6074–1.6122) | 0.2314 | 0.417 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign | 20 MHz | 100 | 337.318 | 3.4068 (2.3076–11.2478) | 0.3270 | 0.504 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign | 110 MHz | 100 | 62.090 | 2.8095 (1.9014–9.2870) | 0.3697 | 0.411 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | verify | 20 MHz | 100 | 184.177 | 1.8798 (1.8769–1.8832) | 0.1975 | 0.509 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | verify | 110 MHz | 100 | 33.895 | 1.5515 (1.5492–1.5536) | 0.2197 | 0.415 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign_mu | 20 MHz | 100 | 336.368 | 3.3969 (2.2996–11.2260) | 0.3267 | 0.504 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-65 | sign_mu | 110 MHz | 100 | 61.901 | 2.8003 (1.8942–9.2662) | 0.3675 | 0.411 | 11.799 | 3.329 | vrefint |
| pico2 | mldsa_native | c | ML-DSA-65 | keypair | 20 MHz | 100 | 190.850 | 2.9742 (2.9721–2.9773) | 0.1076 | 0.779 | 4.551 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-65 | keypair | 150 MHz | 100 | 25.450 | 1.5376 (1.5357–1.5400) | 0.0823 | 0.403 | 17.327 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-65 | sign | 20 MHz | 100 | 424.545 | 6.5375 (3.9616–23.6925) | 0.1645 | 0.770 | 4.551 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-65 | sign | 150 MHz | 100 | 56.614 | 3.3608 (2.0392–12.1542) | 0.1256 | 0.396 | 17.327 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-65 | verify | 20 MHz | 100 | 189.266 | 2.9419 (2.9393–2.9447) | 0.0990 | 0.777 | 4.551 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-65 | verify | 150 MHz | 100 | 25.239 | 1.5192 (1.5176–1.5212) | 0.0760 | 0.401 | 17.327 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-65 | sign_mu | 20 MHz | 100 | 423.688 | 6.5255 (3.9440–23.6925) | 0.1614 | 0.770 | 4.551 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-65 | sign_mu | 150 MHz | 100 | 56.499 | 3.3543 (2.0300–12.1611) | 0.1246 | 0.396 | 17.327 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | keypair | 20 MHz | 100 | 229.234 | 3.5649 (3.5619–3.5674) | 0.1118 | 0.777 | 4.564 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | keypair | 150 MHz | 100 | 30.548 | 1.8405 (1.8386–1.8427) | 0.1009 | 0.402 | 17.256 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | sign | 20 MHz | 100 | 502.352 | 7.7988 (4.7191–30.6146) | 0.2326 | 0.776 | 4.564 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | sign | 150 MHz | 100 | 66.982 | 4.0266 (2.4356–15.8060) | 0.2128 | 0.401 | 17.256 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | verify | 20 MHz | 100 | 227.115 | 3.5361 (3.5335–3.5385) | 0.1149 | 0.778 | 4.564 | 3.300 | setpoint |
| pico2 | pqclean | pqclean_c | ML-DSA-65 | verify | 150 MHz | 100 | 30.270 | 1.8255 (1.8234–1.8275) | 0.1018 | 0.402 | 17.256 | 3.300 | setpoint |
| l552zeq | mldsa_native | c | ML-DSA-87 | keypair | 20 MHz | 100 | 326.698 | 3.3464 (3.2772–3.4047) | 0.2979 | 0.512 | 2.826 | 3.302 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-87 | keypair | 110 MHz | 100 | 59.524 | 2.7743 (2.7154–2.7949) | 0.3988 | 0.423 | 11.994 | 3.326 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-87 | sign | 20 MHz | 100 | 648.509 | 6.4862 (4.2376–16.1448) | 0.4415 | 0.499 | 2.826 | 3.302 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-87 | sign | 110 MHz | 100 | 118.066 | 5.3598 (3.5043–13.3325) | 0.6485 | 0.412 | 11.994 | 3.326 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-87 | verify | 20 MHz | 100 | 323.079 | 3.3145 (3.3108–3.3421) | 0.2996 | 0.512 | 2.826 | 3.302 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-87 | verify | 110 MHz | 100 | 58.817 | 2.7464 (2.7115–2.7507) | 0.3991 | 0.424 | 11.994 | 3.326 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-87 | sign_mu | 20 MHz | 100 | 647.647 | 6.4820 (4.2258–16.1737) | 0.4419 | 0.500 | 2.826 | 3.302 | vrefint |
| l552zeq | mldsa_native | c | ML-DSA-87 | sign_mu | 110 MHz | 100 | 117.897 | 5.3535 (3.4924–13.3474) | 0.6495 | 0.412 | 11.994 | 3.326 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | keypair | 20 MHz | 100 | 267.897 | 2.5164 (2.5105–2.5219) | 0.0769 | 0.469 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | keypair | 110 MHz | 100 | 49.153 | 2.0516 (2.0470–2.0549) | 0.1259 | 0.379 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign | 20 MHz | 100 | 446.910 | 4.2308 (3.0195–10.2055) | 0.1600 | 0.472 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign | 110 MHz | 100 | 81.998 | 3.4468 (2.4573–8.3367) | 0.2337 | 0.381 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | verify | 20 MHz | 100 | 263.366 | 2.4730 (2.4694–2.4779) | 0.0748 | 0.468 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | verify | 110 MHz | 100 | 48.287 | 2.0117 (2.0082–2.0140) | 0.1196 | 0.378 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign_mu | 20 MHz | 100 | 446.140 | 4.2199 (3.0100–10.1978) | 0.1582 | 0.472 | 2.750 | 3.308 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_asm | ML-DSA-87 | sign_mu | 110 MHz | 100 | 81.845 | 3.4362 (2.4482–8.3230) | 0.2284 | 0.381 | 11.767 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | keypair | 20 MHz | 100 | 327.494 | 3.3578 (3.3513–3.3625) | 0.3659 | 0.512 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | keypair | 110 MHz | 100 | 60.267 | 2.7741 (2.7688–2.7798) | 0.4059 | 0.418 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign | 20 MHz | 100 | 521.918 | 5.2900 (3.8493–12.4204) | 0.5233 | 0.506 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign | 110 MHz | 100 | 95.913 | 4.3578 (3.1738–10.2273) | 0.5897 | 0.412 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | verify | 20 MHz | 100 | 319.337 | 3.2652 (3.2596–3.2698) | 0.3479 | 0.510 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | verify | 110 MHz | 100 | 58.691 | 2.6944 (2.6873–2.6982) | 0.3880 | 0.417 | 11.799 | 3.329 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign_mu | 20 MHz | 100 | 520.968 | 5.2821 (3.8430–12.4015) | 0.5237 | 0.506 | 2.762 | 3.305 | vrefint |
| l552zeq | wolfcrypt | wolfcrypt_generic | ML-DSA-87 | sign_mu | 110 MHz | 100 | 95.725 | 4.3500 (3.1660–10.2079) | 0.5889 | 0.412 | 11.799 | 3.329 | vrefint |
| pico2 | mldsa_native | c | ML-DSA-87 | keypair | 20 MHz | 100 | 325.495 | 5.0740 (4.9731–5.0782) | 0.1935 | 0.779 | 4.543 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-87 | keypair | 150 MHz | 100 | 43.405 | 2.6246 (2.5710–2.6274) | 0.1459 | 0.403 | 17.306 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-87 | sign | 20 MHz | 100 | 646.259 | 9.9631 (6.4604–24.9092) | 0.2736 | 0.771 | 4.543 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-87 | sign | 150 MHz | 100 | 86.179 | 5.1251 (3.3275–12.8078) | 0.2043 | 0.396 | 17.306 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-87 | verify | 20 MHz | 100 | 322.079 | 5.0138 (5.0086–5.0167) | 0.1845 | 0.778 | 4.543 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-87 | verify | 150 MHz | 100 | 42.950 | 2.5916 (2.5887–2.5947) | 0.1388 | 0.402 | 17.306 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-87 | sign_mu | 20 MHz | 100 | 645.406 | 9.9550 (6.4478–24.8989) | 0.2760 | 0.771 | 4.543 | 3.300 | setpoint |
| pico2 | mldsa_native | c | ML-DSA-87 | sign_mu | 150 MHz | 100 | 86.066 | 5.1173 (3.3232–12.7932) | 0.2052 | 0.396 | 17.306 | 3.300 | setpoint |

**Energy at the high clock / the low clock (same operation, median)**

| board | lib | alg | op | clocks | time ratio | total energy ratio | dynamic energy ratio |
| --- | --- | --- | --- | --- | --: | --: | --: |
| l552zeq | mlkem_native | ML-KEM-512 | keypair | 110 / 20 MHz | 0.184 | 0.842 | 1.398 |
| l552zeq | mlkem_native | ML-KEM-512 | encaps | 110 / 20 MHz | 0.184 | 0.833 | 1.388 |
| l552zeq | mlkem_native | ML-KEM-512 | decaps | 110 / 20 MHz | 0.184 | 0.834 | 1.402 |
| l552zeq | mlkem_native | ML-KEM-512 | decaps_invalid | 110 / 20 MHz | 0.184 | 0.834 | 1.401 |
| l552zeq | wolfcrypt | ML-KEM-512 | keypair | 110 / 20 MHz | 0.186 | 0.818 | 1.693 |
| l552zeq | wolfcrypt | ML-KEM-512 | encaps | 110 / 20 MHz | 0.186 | 0.817 | 1.729 |
| l552zeq | wolfcrypt | ML-KEM-512 | decaps | 110 / 20 MHz | 0.188 | 0.820 | 1.575 |
| l552zeq | wolfcrypt | ML-KEM-512 | decaps_invalid | 110 / 20 MHz | 0.187 | 0.819 | 1.627 |
| l552zeq | wolfcrypt | ML-KEM-512 | keypair | 110 / 20 MHz | 0.186 | 0.826 | 1.101 |
| l552zeq | wolfcrypt | ML-KEM-512 | encaps | 110 / 20 MHz | 0.186 | 0.824 | 1.111 |
| l552zeq | wolfcrypt | ML-KEM-512 | decaps | 110 / 20 MHz | 0.187 | 0.827 | 1.087 |
| l552zeq | wolfcrypt | ML-KEM-512 | decaps_invalid | 110 / 20 MHz | 0.187 | 0.826 | 1.091 |
| pico2 | mlkem_native | ML-KEM-512 | keypair | 150 / 20 MHz | 0.133 | 0.515 | 0.749 |
| pico2 | mlkem_native | ML-KEM-512 | encaps | 150 / 20 MHz | 0.133 | 0.514 | 0.747 |
| pico2 | mlkem_native | ML-KEM-512 | decaps | 150 / 20 MHz | 0.133 | 0.514 | 0.741 |
| pico2 | mlkem_native | ML-KEM-512 | decaps_invalid | 150 / 20 MHz | 0.133 | 0.514 | 0.746 |
| l552zeq | libcrux | ML-KEM-768 | keypair | 110 / 20 MHz | 0.186 | 0.825 | 1.340 |
| l552zeq | libcrux | ML-KEM-768 | encaps | 110 / 20 MHz | 0.186 | 0.822 | 1.338 |
| l552zeq | libcrux | ML-KEM-768 | decaps | 110 / 20 MHz | 0.186 | 0.824 | 1.344 |
| l552zeq | libcrux | ML-KEM-768 | decaps_invalid | 110 / 20 MHz | 0.186 | 0.824 | 1.350 |
| l552zeq | mlkem_native | ML-KEM-768 | keypair | 110 / 20 MHz | 0.183 | 0.841 | 1.398 |
| l552zeq | mlkem_native | ML-KEM-768 | encaps | 110 / 20 MHz | 0.183 | 0.833 | 1.321 |
| l552zeq | mlkem_native | ML-KEM-768 | decaps | 110 / 20 MHz | 0.183 | 0.835 | 1.330 |
| l552zeq | mlkem_native | ML-KEM-768 | decaps_invalid | 110 / 20 MHz | 0.183 | 0.835 | 1.333 |
| l552zeq | pqclean | ML-KEM-768 | keypair | 110 / 20 MHz | 0.184 | 0.826 | 0.996 |
| l552zeq | pqclean | ML-KEM-768 | encaps | 110 / 20 MHz | 0.183 | 0.824 | 1.018 |
| l552zeq | pqclean | ML-KEM-768 | decaps | 110 / 20 MHz | 0.183 | 0.816 | 0.940 |
| l552zeq | pqclean | ML-KEM-768 | decaps_invalid | 110 / 20 MHz | 0.183 | 0.816 | 0.944 |
| l552zeq | wolfcrypt | ML-KEM-768 | keypair | 110 / 20 MHz | 0.186 | 0.817 | 1.730 |
| l552zeq | wolfcrypt | ML-KEM-768 | encaps | 110 / 20 MHz | 0.186 | 0.815 | 1.795 |
| l552zeq | wolfcrypt | ML-KEM-768 | decaps | 110 / 20 MHz | 0.186 | 0.817 | 1.737 |
| l552zeq | wolfcrypt | ML-KEM-768 | decaps_invalid | 110 / 20 MHz | 0.186 | 0.817 | 1.777 |
| l552zeq | wolfcrypt | ML-KEM-768 | keypair | 110 / 20 MHz | 0.184 | 0.824 | 1.138 |
| l552zeq | wolfcrypt | ML-KEM-768 | encaps | 110 / 20 MHz | 0.184 | 0.822 | 1.143 |
| l552zeq | wolfcrypt | ML-KEM-768 | decaps | 110 / 20 MHz | 0.185 | 0.824 | 1.134 |
| l552zeq | wolfcrypt | ML-KEM-768 | decaps_invalid | 110 / 20 MHz | 0.185 | 0.824 | 1.136 |
| pico2 | mlkem_native | ML-KEM-768 | keypair | 150 / 20 MHz | 0.133 | 0.516 | 0.755 |
| pico2 | mlkem_native | ML-KEM-768 | encaps | 150 / 20 MHz | 0.133 | 0.515 | 0.738 |
| pico2 | mlkem_native | ML-KEM-768 | decaps | 150 / 20 MHz | 0.133 | 0.516 | 0.743 |
| pico2 | mlkem_native | ML-KEM-768 | decaps_invalid | 150 / 20 MHz | 0.133 | 0.516 | 0.736 |
| pico2 | pqclean | ML-KEM-768 | keypair | 150 / 20 MHz | 0.133 | 0.513 | 0.909 |
| pico2 | pqclean | ML-KEM-768 | encaps | 150 / 20 MHz | 0.133 | 0.513 | 0.928 |
| pico2 | pqclean | ML-KEM-768 | decaps | 150 / 20 MHz | 0.133 | 0.512 | 0.945 |
| pico2 | pqclean | ML-KEM-768 | decaps_invalid | 150 / 20 MHz | 0.133 | 0.512 | 0.943 |
| l552zeq | libcrux | ML-KEM-1024 | keypair | 110 / 20 MHz | 0.187 | 0.833 | 1.354 |
| l552zeq | libcrux | ML-KEM-1024 | encaps | 110 / 20 MHz | 0.187 | 0.829 | 1.332 |
| l552zeq | libcrux | ML-KEM-1024 | decaps | 110 / 20 MHz | 0.186 | 0.828 | 1.335 |
| l552zeq | libcrux | ML-KEM-1024 | decaps_invalid | 110 / 20 MHz | 0.186 | 0.829 | 1.349 |
| l552zeq | mlkem_native | ML-KEM-1024 | keypair | 110 / 20 MHz | 0.183 | 0.841 | 1.348 |
| l552zeq | mlkem_native | ML-KEM-1024 | encaps | 110 / 20 MHz | 0.182 | 0.834 | 1.360 |
| l552zeq | mlkem_native | ML-KEM-1024 | decaps | 110 / 20 MHz | 0.183 | 0.835 | 1.350 |
| l552zeq | mlkem_native | ML-KEM-1024 | decaps_invalid | 110 / 20 MHz | 0.183 | 0.835 | 1.349 |
| l552zeq | wolfcrypt | ML-KEM-1024 | keypair | 110 / 20 MHz | 0.185 | 0.816 | 1.748 |
| l552zeq | wolfcrypt | ML-KEM-1024 | encaps | 110 / 20 MHz | 0.185 | 0.815 | 1.769 |
| l552zeq | wolfcrypt | ML-KEM-1024 | decaps | 110 / 20 MHz | 0.185 | 0.816 | 1.728 |
| l552zeq | wolfcrypt | ML-KEM-1024 | decaps_invalid | 110 / 20 MHz | 0.185 | 0.815 | 1.739 |
| l552zeq | wolfcrypt | ML-KEM-1024 | keypair | 110 / 20 MHz | 0.184 | 0.823 | 1.156 |
| l552zeq | wolfcrypt | ML-KEM-1024 | encaps | 110 / 20 MHz | 0.184 | 0.822 | 1.159 |
| l552zeq | wolfcrypt | ML-KEM-1024 | decaps | 110 / 20 MHz | 0.184 | 0.824 | 1.155 |
| l552zeq | wolfcrypt | ML-KEM-1024 | decaps_invalid | 110 / 20 MHz | 0.184 | 0.823 | 1.154 |
| pico2 | mlkem_native | ML-KEM-1024 | keypair | 150 / 20 MHz | 0.133 | 0.517 | 0.764 |
| pico2 | mlkem_native | ML-KEM-1024 | encaps | 150 / 20 MHz | 0.133 | 0.516 | 0.769 |
| pico2 | mlkem_native | ML-KEM-1024 | decaps | 150 / 20 MHz | 0.133 | 0.516 | 0.758 |
| pico2 | mlkem_native | ML-KEM-1024 | decaps_invalid | 150 / 20 MHz | 0.133 | 0.516 | 0.757 |
| l552zeq | mldsa_native | ML-DSA-44 | keypair | 110 / 20 MHz | 0.182 | 0.829 | 1.310 |
| l552zeq | mldsa_native | ML-DSA-44 | sign | 110 / 20 MHz | 0.182 | 0.827 | 1.429 |
| l552zeq | mldsa_native | ML-DSA-44 | verify | 110 / 20 MHz | 0.182 | 0.828 | 1.311 |
| l552zeq | mldsa_native | ML-DSA-44 | sign_mu | 110 / 20 MHz | 0.182 | 0.826 | 1.434 |
| l552zeq | wolfcrypt | ML-DSA-44 | keypair | 110 / 20 MHz | 0.184 | 0.817 | 1.526 |
| l552zeq | wolfcrypt | ML-DSA-44 | sign | 110 / 20 MHz | 0.184 | 0.817 | 1.340 |
| l552zeq | wolfcrypt | ML-DSA-44 | verify | 110 / 20 MHz | 0.184 | 0.815 | 1.469 |
| l552zeq | wolfcrypt | ML-DSA-44 | sign_mu | 110 / 20 MHz | 0.184 | 0.816 | 1.359 |
| l552zeq | wolfcrypt | ML-DSA-44 | keypair | 110 / 20 MHz | 0.185 | 0.827 | 1.106 |
| l552zeq | wolfcrypt | ML-DSA-44 | sign | 110 / 20 MHz | 0.185 | 0.825 | 1.121 |
| l552zeq | wolfcrypt | ML-DSA-44 | verify | 110 / 20 MHz | 0.184 | 0.826 | 1.111 |
| l552zeq | wolfcrypt | ML-DSA-44 | sign_mu | 110 / 20 MHz | 0.185 | 0.824 | 1.120 |
| pico2 | mldsa_native | ML-DSA-44 | keypair | 150 / 20 MHz | 0.133 | 0.517 | 0.781 |
| pico2 | mldsa_native | ML-DSA-44 | sign | 150 / 20 MHz | 0.133 | 0.514 | 0.762 |
| pico2 | mldsa_native | ML-DSA-44 | verify | 150 / 20 MHz | 0.133 | 0.516 | 0.771 |
| pico2 | mldsa_native | ML-DSA-44 | sign_mu | 150 / 20 MHz | 0.133 | 0.514 | 0.763 |
| l552zeq | mldsa_native | ML-DSA-65 | keypair | 110 / 20 MHz | 0.182 | 0.831 | 1.305 |
| l552zeq | mldsa_native | ML-DSA-65 | sign | 110 / 20 MHz | 0.182 | 0.826 | 1.462 |
| l552zeq | mldsa_native | ML-DSA-65 | verify | 110 / 20 MHz | 0.182 | 0.830 | 1.322 |
| l552zeq | mldsa_native | ML-DSA-65 | sign_mu | 110 / 20 MHz | 0.182 | 0.825 | 1.493 |
| l552zeq | pqclean | ML-DSA-65 | keypair | 110 / 20 MHz | 0.183 | 0.826 | 1.013 |
| l552zeq | pqclean | ML-DSA-65 | sign | 110 / 20 MHz | 0.182 | 0.827 | 1.032 |
| l552zeq | pqclean | ML-DSA-65 | verify | 110 / 20 MHz | 0.182 | 0.828 | 1.016 |
| l552zeq | wolfcrypt | ML-DSA-65 | keypair | 110 / 20 MHz | 0.184 | 0.816 | 1.579 |
| l552zeq | wolfcrypt | ML-DSA-65 | sign | 110 / 20 MHz | 0.184 | 0.817 | 1.399 |
| l552zeq | wolfcrypt | ML-DSA-65 | verify | 110 / 20 MHz | 0.184 | 0.814 | 1.530 |
| l552zeq | wolfcrypt | ML-DSA-65 | sign_mu | 110 / 20 MHz | 0.184 | 0.817 | 1.414 |
| l552zeq | wolfcrypt | ML-DSA-65 | keypair | 110 / 20 MHz | 0.184 | 0.826 | 1.109 |
| l552zeq | wolfcrypt | ML-DSA-65 | sign | 110 / 20 MHz | 0.184 | 0.825 | 1.131 |
| l552zeq | wolfcrypt | ML-DSA-65 | verify | 110 / 20 MHz | 0.184 | 0.825 | 1.112 |
| l552zeq | wolfcrypt | ML-DSA-65 | sign_mu | 110 / 20 MHz | 0.184 | 0.824 | 1.125 |
| pico2 | mldsa_native | ML-DSA-65 | keypair | 150 / 20 MHz | 0.133 | 0.517 | 0.765 |
| pico2 | mldsa_native | ML-DSA-65 | sign | 150 / 20 MHz | 0.133 | 0.514 | 0.764 |
| pico2 | mldsa_native | ML-DSA-65 | verify | 150 / 20 MHz | 0.133 | 0.516 | 0.768 |
| pico2 | mldsa_native | ML-DSA-65 | sign_mu | 150 / 20 MHz | 0.133 | 0.514 | 0.772 |
| pico2 | pqclean | ML-DSA-65 | keypair | 150 / 20 MHz | 0.133 | 0.516 | 0.902 |
| pico2 | pqclean | ML-DSA-65 | sign | 150 / 20 MHz | 0.133 | 0.516 | 0.915 |
| pico2 | pqclean | ML-DSA-65 | verify | 150 / 20 MHz | 0.133 | 0.516 | 0.886 |
| l552zeq | mldsa_native | ML-DSA-87 | keypair | 110 / 20 MHz | 0.182 | 0.829 | 1.339 |
| l552zeq | mldsa_native | ML-DSA-87 | sign | 110 / 20 MHz | 0.182 | 0.826 | 1.469 |
| l552zeq | mldsa_native | ML-DSA-87 | verify | 110 / 20 MHz | 0.182 | 0.829 | 1.332 |
| l552zeq | mldsa_native | ML-DSA-87 | sign_mu | 110 / 20 MHz | 0.182 | 0.826 | 1.470 |
| l552zeq | wolfcrypt | ML-DSA-87 | keypair | 110 / 20 MHz | 0.183 | 0.815 | 1.638 |
| l552zeq | wolfcrypt | ML-DSA-87 | sign | 110 / 20 MHz | 0.183 | 0.815 | 1.461 |
| l552zeq | wolfcrypt | ML-DSA-87 | verify | 110 / 20 MHz | 0.183 | 0.813 | 1.599 |
| l552zeq | wolfcrypt | ML-DSA-87 | sign_mu | 110 / 20 MHz | 0.183 | 0.814 | 1.444 |
| l552zeq | wolfcrypt | ML-DSA-87 | keypair | 110 / 20 MHz | 0.184 | 0.826 | 1.109 |
| l552zeq | wolfcrypt | ML-DSA-87 | sign | 110 / 20 MHz | 0.184 | 0.824 | 1.127 |
| l552zeq | wolfcrypt | ML-DSA-87 | verify | 110 / 20 MHz | 0.184 | 0.825 | 1.115 |
| l552zeq | wolfcrypt | ML-DSA-87 | sign_mu | 110 / 20 MHz | 0.184 | 0.824 | 1.125 |
| pico2 | mldsa_native | ML-DSA-87 | keypair | 150 / 20 MHz | 0.133 | 0.517 | 0.754 |
| pico2 | mldsa_native | ML-DSA-87 | sign | 150 / 20 MHz | 0.133 | 0.514 | 0.747 |
| pico2 | mldsa_native | ML-DSA-87 | verify | 150 / 20 MHz | 0.133 | 0.517 | 0.752 |
| pico2 | mldsa_native | ML-DSA-87 | sign_mu | 150 / 20 MHz | 0.133 | 0.514 | 0.744 |
