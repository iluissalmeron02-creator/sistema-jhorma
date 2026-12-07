def seed_demo(service):
    """Sólo se ejecuta con --demo; nunca agrega registros a la base real."""
    if service.db.conn.execute("SELECT 1 FROM products LIMIT 1").fetchone():
        return
    rows = [
        ("759000000001", "Harina de maíz 1 kg", "Víveres", "1.20", "24", "5"),
        ("759000000002", "Arroz blanco 1 kg", "Víveres", "1.40", "18", "4"),
        ("759000000003", "Aceite vegetal 1 L", "Víveres", "3.50", "8", "3"),
        ("759000000004", "Café molido 200 g", "Víveres", "2.80", "10", "3"),
        ("759000000005", "Refresco cola 1,5 L", "Bebidas", "2.00", "12", "4"),
        ("759000000006", "Agua mineral 600 ml", "Bebidas", "0.65", "30", "6"),
        ("759000000007", "Helado de chocolate", "Helados", "1.00", "2", "3"),
        ("759000000008", "Jabón de baño", "Limpieza", "1.10", "0", "4"),
        ("759000000009", "Queso blanco · kg", "Charcutería", "5.00", "6.500", "1.500"),
        ("759000000010", "Azúcar 1 kg", "Víveres", "1.30", "7", "5"),
    ]
    for code, name, category, price, stock, critical in rows:
        service.products.save(barcode=code, name=name, category=category, price=price, stock=stock, critical=critical)
    service.customers.save("María Pérez", "V-12345678", "0412-555-0101")
    service.customers.save("José Rodríguez", "V-87654321", "0414-555-0102")
