| id | seeded error | simulation result | failing tests |
|---|---|---|---|
| M01 | RX CRC16 wrong polynomial | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets |
| M02 | CRC5 wrong residual constant | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets |
| M03 | TX stuffs after 7 ones (off-by-one) | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration |
| M04 | RX de-stuffs after 5 ones | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets |
| M05 | NRZI polarity inverted in TX | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets |
| M06 | TX sends CRC16 LSB first | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration |
| M07 | EOP with a single SE0 bit | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets |
| M08 | RX CRC also covers the PID | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets |
| M09 | stuff counter ignores the SYNC 1 | SURVIVED |  |
| M10 | TX CRC16 seeded with 0 | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling |
| M11 | data toggle never flips | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling |
| M12 | address applied before status stage | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling |
| M13 | endpoint number not checked | KILLED by sim | test_usb_error_handling |
| M14 | LS J/K polarity not swapped (RX) | KILLED by sim | test_usb_ls_enumeration |
| M15 | wLength ignored | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration |
| M16 | advance on IN instead of on ACK | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling |
| M17 | token CRC5 not checked | KILLED by sim | test_usb_error_handling |
| M18 | data CRC16 not checked | KILLED by sim | test_usb_error_handling, test_usb_random_out_packets |
| M19 | no bus turnaround delay | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets |
| M20 | SYNC hunt needs all 7 zeros | KILLED by sim | test_usb_error_handling |
