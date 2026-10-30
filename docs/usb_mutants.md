| id | seeded error | simulation result | failing tests |
|---|---|---|---|
| M01 | RX CRC16 wrong polynomial | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets, test_usb_chapter9_requests, test_usb_bus_robustness |
| M02 | CRC5 wrong residual constant | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets, test_usb_chapter9_requests, test_usb_bus_robustness |
| M03 | TX stuffs after 7 ones (off-by-one) | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_chapter9_requests, test_usb_bus_robustness |
| M04 | RX de-stuffs after 5 ones | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets, test_usb_chapter9_requests, test_usb_bus_robustness |
| M05 | NRZI polarity inverted in TX | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets, test_usb_chapter9_requests, test_usb_bus_robustness |
| M06 | TX sends CRC16 LSB first | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_chapter9_requests, test_usb_bus_robustness |
| M07 | EOP with a single SE0 bit | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets, test_usb_chapter9_requests, test_usb_bus_robustness |
| M08 | RX CRC also covers the PID | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets, test_usb_chapter9_requests, test_usb_bus_robustness |
| M09 | stuff counter ignores the SYNC 1 | SURVIVED (equivalent, see note) |  |
| M10 | TX CRC16 seeded with 0 | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_chapter9_requests, test_usb_bus_robustness |
| M11 | data toggle never flips | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_chapter9_requests, test_usb_bus_robustness |
| M12 | address applied before status stage | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_chapter9_requests, test_usb_bus_robustness |
| M13 | endpoint number not checked | KILLED by sim | test_usb_error_handling |
| M14 | LS J/K polarity not swapped (RX) | KILLED by sim | test_usb_ls_enumeration, test_usb_bus_robustness |
| M15 | wLength ignored | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_chapter9_requests |
| M21 | R1: zero-byte packet reuses stale PID | KILLED by sim | test_usb_bus_robustness |
| M22 | R2: bmRequestType not checked | KILLED by sim | test_usb_chapter9_requests |
| M23 | R5: SET_CONFIGURATION value not range-checked | KILLED by sim | test_usb_chapter9_requests |
| M16 | advance on IN instead of on ACK | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_chapter9_requests, test_usb_bus_robustness |
| M17 | token CRC5 not checked | KILLED by sim | test_usb_error_handling |
| M18 | data CRC16 not checked | KILLED by sim | test_usb_error_handling, test_usb_random_out_packets |
| M19 | no bus turnaround delay | KILLED by sim | test_usb_fs_enumeration, test_usb_ls_enumeration, test_usb_error_handling, test_usb_random_out_packets, test_usb_chapter9_requests, test_usb_bus_robustness |
| M20 | SYNC hunt needs all 7 zeros | KILLED by sim | test_usb_error_handling, test_usb_bus_robustness |

**22/23 killed. M09 survives because it is equivalent at the device boundary.** Removing the SYNC's final
1 from the stuff counter only matters when the first five PID bits are all 1. A PID byte has
bits 7:4 = ~bits 3:0, so bit 4 = ~bit 0. That means bits 0..4 can never all be 1 in a valid PID, so
the sixth consecutive 1 never happens. Any packet that triggers the difference has an invalid PID,
and `usb_dev` drops it through `pid_ok` either way. The only observable difference is whether the
PHY reports `pkt_ok` for a corrupt-PID packet, and nothing consumes that. To hunt the mutant we added an
MDATA (0x0F) packet to `test_usb_bus_robustness`. It has 4 leading ones, i.e. 5 with the SYNC 1, so no stuff
bit, confirming the boundary case. It still survives, as the argument predicts. The RTL keeps the
spec-correct `ones <= 1`.
