# pcie

PCIe Gen1/Gen2 数字链路与事务层控制器，基于 16-bit PIPE 接口对接 FPGA GTP/GTH PMA。

## 特性

- LTSSM 链路训练状态机：`Detect -> Polling -> Config -> L0` 与 `Recovery`
- 3DW TLP 帧收发与 IEEE 802.3 LCRC-32 硬件校验
- `bar0` 基址配置、`msi` 中断触发与 `irq_set` 软件注入
- `0xF4 arch_id`、`0xF8 cap`、`0xFC version` 只读自发现头

## 许可证

任选其一：[MIT](LICENSE-MIT) / [Apache 2.0](LICENSE-APACHE) / [木兰宽松许可证 第2版](LICENSE-MULAN)。
