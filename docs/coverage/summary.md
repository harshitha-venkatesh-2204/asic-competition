| file | metric | covered | % |
|---|---|---|---|
| pe_core.v | line | 57/57 | 100.0 |
| pe_core.v | toggle | 444/444 | 100.0 |
| pe_fifo.v | line | 11/11 | 100.0 |
| pe_fifo.v | toggle | 122/122 | 100.0 |
| project.v | line | 48/48 | 100.0 |
| project.v | toggle | 541/560 | 96.6 |
| usb_dev.v | line | 72/77 | 93.5 |
| usb_dev.v | toggle | 425/464 | 91.6 |
| usb_phy.v | line | 56/58 | 96.6 |
| usb_phy.v | toggle | 345/360 | 95.8 |
| **all RTL** | line | 244/251 | **97.2** |
| **all RTL** | toggle | 1877/1950 | **96.3** |
hole: project.v 115 v_toggle _unused:0->1
hole: project.v 115 v_toggle _unused:1->0
hole: project.v 24 v_toggle ui_in[5]:1->0
hole: project.v 24 v_toggle ui_in[6]:1->0
hole: project.v 24 v_toggle ui_in[7]:1->0
hole: project.v 42 v_toggle usb_addr[4]:0->1
hole: project.v 42 v_toggle usb_addr[4]:1->0
hole: project.v 42 v_toggle usb_addr[6]:0->1
hole: project.v 42 v_toggle usb_addr[6]:1->0
hole: project.v 42 v_toggle usb_req[4]:0->1
hole: project.v 42 v_toggle usb_req[4]:1->0
hole: project.v 42 v_toggle usb_req[5]:0->1
hole: project.v 42 v_toggle usb_req[5]:1->0
hole: project.v 42 v_toggle usb_req[6]:0->1
hole: project.v 42 v_toggle usb_req[6]:1->0
hole: project.v 42 v_toggle usb_req[7]:0->1
hole: project.v 42 v_toggle usb_req[7]:1->0
hole: project.v 48 v_toggle status[0]:0->1
hole: project.v 48 v_toggle status[0]:1->0
hole: usb_dev.v 130 v_line if
hole: usb_dev.v 131 v_line if
hole: usb_dev.v 131 v_line else
hole: usb_dev.v 135 v_line else
hole: usb_dev.v 21 v_toggle addr[4]:0->1
hole: usb_dev.v 21 v_toggle addr[4]:1->0
hole: usb_dev.v 21 v_toggle addr[6]:0->1
hole: usb_dev.v 21 v_toggle addr[6]:1->0
hole: usb_dev.v 21 v_toggle last_req[4]:0->1
hole: usb_dev.v 21 v_toggle last_req[4]:1->0
hole: usb_dev.v 21 v_toggle last_req[5]:0->1
hole: usb_dev.v 21 v_toggle last_req[5]:1->0
hole: usb_dev.v 21 v_toggle last_req[6]:0->1
hole: usb_dev.v 21 v_toggle last_req[6]:1->0
hole: usb_dev.v 21 v_toggle last_req[7]:0->1
hole: usb_dev.v 21 v_toggle last_req[7]:1->0
hole: usb_dev.v 23 v_toggle last[0]:1->0
hole: usb_dev.v 23 v_toggle last[1]:1->0
hole: usb_dev.v 24 v_toggle half[0]:1->0
hole: usb_dev.v 24 v_toggle half[4]:0->1
hole: usb_dev.v 24 v_toggle half[4]:1->0
hole: usb_dev.v 35 v_toggle tx_len[2]:0->1
hole: usb_dev.v 35 v_toggle tx_len[2]:1->0
hole: usb_dev.v 35 v_toggle tx_idx[3]:0->1
hole: usb_dev.v 35 v_toggle tx_idx[3]:1->0
hole: usb_dev.v 46 v_toggle rem[2]:0->1
hole: usb_dev.v 46 v_toggle rem[2]:1->0
hole: usb_dev.v 46 v_toggle rem[5]:0->1
hole: usb_dev.v 46 v_toggle rem[5]:1->0
hole: usb_dev.v 66 v_line else
hole: usb_dev.v 77 v_toggle mode[2]:0->1
hole: usb_dev.v 77 v_toggle mode[2]:1->0
hole: usb_dev.v 77 v_toggle sent[2]:0->1
hole: usb_dev.v 77 v_toggle sent[2]:1->0
hole: usb_dev.v 77 v_toggle new_addr[4]:0->1
hole: usb_dev.v 77 v_toggle new_addr[4]:1->0
hole: usb_dev.v 77 v_toggle new_addr[6]:0->1
hole: usb_dev.v 77 v_toggle new_addr[6]:1->0
hole: usb_dev.v 78 v_toggle rlen[2]:0->1
hole: usb_dev.v 78 v_toggle rlen[2]:1->0
hole: usb_dev.v 79 v_toggle want[5]:0->1
hole: usb_dev.v 79 v_toggle want[5]:1->0
hole: usb_dev.v 80 v_toggle chunk[2]:0->1
hole: usb_dev.v 80 v_toggle chunk[2]:1->0
hole: usb_phy.v 137 v_line case
hole: usb_phy.v 19 v_toggle half[0]:1->0
hole: usb_phy.v 19 v_toggle half[4]:0->1
hole: usb_phy.v 19 v_toggle half[4]:1->0
hole: usb_phy.v 20 v_toggle last[0]:1->0
hole: usb_phy.v 20 v_toggle last[1]:1->0
hole: usb_phy.v 77 v_line else
hole: usb_phy.v 91 v_toggle last[0]:1->0
hole: usb_phy.v 91 v_toggle last[1]:1->0
hole: usb_phy.v 92 v_toggle len[2]:0->1
hole: usb_phy.v 92 v_toggle len[2]:1->0
hole: usb_phy.v 93 v_toggle idx[3]:0->1
hole: usb_phy.v 93 v_toggle idx[3]:1->0
hole: usb_phy.v 98 v_toggle bi[3]:0->1
hole: usb_phy.v 98 v_toggle bi[3]:1->0
hole: usb_phy.v 99 v_toggle lenr[2]:0->1
hole: usb_phy.v 99 v_toggle lenr[2]:1->0
