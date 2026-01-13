#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Приложение "Учёт товаров по накладным"
Версия 1.2 - исправлены поля ввода

Запуск:
    python3 invoice_app.py (Linux)
    python invoice_app.py (Windows)
"""

import http.server
import socketserver
import sqlite3
import json
import os
import webbrowser
import urllib.parse
from datetime import datetime

PORT = 8877
DB_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'invoices.db')

def init_db():
    """Инициализация базы данных"""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    
    c.execute('''CREATE TABLE IF NOT EXISTS invoices (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        supplier TEXT DEFAULT '',
        number TEXT DEFAULT '',
        date TEXT DEFAULT ''
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS products (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        invoice_id INTEGER NOT NULL,
        barcode TEXT DEFAULT '',
        name TEXT DEFAULT '',
        price REAL DEFAULT 0,
        unit TEXT DEFAULT 'шт',
        qty REAL DEFAULT 1,
        vat REAL DEFAULT 0,
        imp_mark REAL DEFAULT 0,
        own_mark REAL DEFAULT 0,
        retail REAL DEFAULT 0,
        FOREIGN KEY (invoice_id) REFERENCES invoices(id)
    )''')
    
    c.execute('''CREATE TABLE IF NOT EXISTS catalog (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        barcode TEXT UNIQUE NOT NULL,
        name TEXT DEFAULT '',
        unit TEXT DEFAULT 'шт'
    )''')
    
    conn.commit()
    conn.close()

def get_db():
    """Получить соединение с БД"""
    conn = sqlite3.connect(DB_FILE)
    conn.row_factory = sqlite3.Row
    return conn

def calculate_retail(price, qty, vat, imp_mark, own_mark):
    """Расчёт розничной цены"""
    try:
        price = float(price) if price else 0
        qty = float(qty) if qty and float(qty) != 0 else 1
        vat = float(vat) if vat else 0
        imp_mark = float(imp_mark) if imp_mark else 0
        own_mark = float(own_mark) if own_mark else 0
        
        base = price / (1 + imp_mark / 100) if imp_mark != -100 else price
        with_markup = base * (1 + own_mark / 100)
        vat_per_unit = vat / qty
        retail = with_markup + vat_per_unit
        
        return round(retail, 2)
    except:
        return 0

def add_to_catalog(conn, barcode, name, unit):
    """Добавить товар в справочник (если есть штрихкод)"""
    if barcode and barcode.strip():
        try:
            conn.execute(
                'INSERT OR REPLACE INTO catalog (barcode, name, unit) VALUES (?, ?, ?)',
                (barcode.strip(), name or '', unit or 'шт')
            )
        except:
            pass

HTML_PAGE = '''<!DOCTYPE html>
<html lang="ru">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Учёт товаров по накладным</title>
    <style>
        * {
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }
        
        body {
            font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif;
            background: #f0f2f5;
            min-height: 100vh;
            display: flex;
        }
        
        .sidebar {
            width: 280px;
            min-width: 280px;
            background: #1e293b;
            color: white;
            padding: 20px;
            display: flex;
            flex-direction: column;
            height: 100vh;
            overflow-y: auto;
        }
        
        .sidebar h2 {
            margin-bottom: 20px;
            font-size: 1.3em;
        }
        
        .btn-new {
            background: #22c55e;
            color: white;
            border: none;
            padding: 12px 20px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 1em;
            margin-bottom: 20px;
            transition: background 0.2s;
        }
        
        .btn-new:hover {
            background: #16a34a;
        }
        
        .invoice-list {
            flex: 1;
            overflow-y: auto;
        }
        
        .invoice-item {
            background: #334155;
            padding: 12px;
            border-radius: 8px;
            margin-bottom: 10px;
            cursor: pointer;
            transition: all 0.2s;
            position: relative;
        }
        
        .invoice-item:hover {
            background: #475569;
        }
        
        .invoice-item.active {
            background: #22c55e;
        }
        
        .invoice-item .invoice-number {
            font-weight: bold;
            margin-bottom: 4px;
        }
        
        .invoice-item .invoice-info {
            font-size: 0.85em;
            opacity: 0.8;
        }
        
        .invoice-item .delete-btn {
            position: absolute;
            right: 8px;
            top: 8px;
            background: #ef4444;
            color: white;
            border: none;
            width: 24px;
            height: 24px;
            border-radius: 4px;
            cursor: pointer;
            opacity: 0;
            transition: opacity 0.2s;
        }
        
        .invoice-item:hover .delete-btn {
            opacity: 1;
        }
        
        .sidebar-footer {
            margin-top: 20px;
            padding-top: 20px;
            border-top: 1px solid #475569;
        }
        
        .sidebar-footer button {
            width: 100%;
            padding: 10px;
            margin-bottom: 10px;
            border: none;
            border-radius: 6px;
            cursor: pointer;
            font-size: 0.9em;
            transition: background 0.2s;
        }
        
        .btn-export-db {
            background: #3b82f6;
            color: white;
        }
        
        .btn-import-db {
            background: #8b5cf6;
            color: white;
        }
        
        .db-info {
            font-size: 0.75em;
            opacity: 0.6;
            margin-top: 10px;
            word-break: break-all;
        }
        
        .main {
            flex: 1;
            padding: 20px;
            overflow-y: auto;
            height: 100vh;
        }
        
        .empty-state {
            display: flex;
            align-items: center;
            justify-content: center;
            height: 100%;
            color: #64748b;
            font-size: 1.2em;
        }
        
        .invoice-header {
            background: white;
            padding: 20px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            margin-bottom: 20px;
            display: grid;
            grid-template-columns: 2fr 1fr 1fr;
            gap: 15px;
        }
        
        .form-group {
            display: flex;
            flex-direction: column;
        }
        
        .form-group label {
            font-size: 0.85em;
            color: #64748b;
            margin-bottom: 5px;
        }
        
        .form-group input, .form-group select {
            padding: 10px;
            border: 1px solid #e2e8f0;
            border-radius: 6px;
            font-size: 1em;
        }
        
        .form-group input:focus, .form-group select:focus {
            outline: none;
            border-color: #22c55e;
        }
        
        .form-group input::placeholder {
            color: #cbd5e1;
        }
        
        .product-form {
            background: white;
            padding: 20px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            margin-bottom: 20px;
        }
        
        .product-form h3 {
            margin-bottom: 15px;
            color: #1e293b;
        }
        
        .form-grid {
            display: grid;
            grid-template-columns: repeat(4, 1fr);
            gap: 15px;
        }
        
        .form-grid .full-width {
            grid-column: 1 / -1;
        }
        
        .form-grid .name-field input {
            font-size: 18px;
            font-weight: 500;
        }
        
        .retail-field input {
            background: #dcfce7 !important;
            font-weight: bold;
            color: #166534;
        }
        
        .form-buttons {
            display: flex;
            gap: 10px;
            margin-top: 15px;
        }
        
        .btn-add {
            background: #22c55e;
            color: white;
            border: none;
            padding: 12px 24px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 1em;
            transition: background 0.2s;
        }
        
        .btn-add:hover {
            background: #16a34a;
        }
        
        .btn-clear {
            background: #94a3b8;
            color: white;
            border: none;
            padding: 12px 24px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 1em;
            transition: background 0.2s;
        }
        
        .btn-voice {
            background: #ef4444;
            color: white;
            border: none;
            padding: 12px 24px;
            border-radius: 8px;
            cursor: pointer;
            font-size: 1em;
            transition: background 0.2s;
        }
        
        .btn-voice.recording {
            animation: pulse 1s infinite;
        }
        
        @keyframes pulse {
            0%, 100% { opacity: 1; }
            50% { opacity: 0.5; }
        }
        
        .catalog-info {
            padding: 10px 15px;
            border-radius: 6px;
            margin-top: 15px;
            display: none;
        }
        
        .catalog-info.found {
            display: block;
            background: #dcfce7;
            color: #166534;
        }
        
        .catalog-info.not-found {
            display: block;
            background: #fef3c7;
            color: #92400e;
        }
        
        .search-box {
            background: white;
            padding: 15px 20px;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            margin-bottom: 20px;
        }
        
        .search-box input {
            width: 100%;
            padding: 12px;
            border: 1px solid #e2e8f0;
            border-radius: 6px;
            font-size: 1em;
        }
        
        .products-table-container {
            background: white;
            border-radius: 12px;
            box-shadow: 0 2px 8px rgba(0,0,0,0.1);
            overflow: hidden;
            margin-bottom: 20px;
        }
        
        .products-table-scroll {
            max-height: 45vh;
            overflow-y: auto;
        }
        
        .products-table {
            width: 100%;
            border-collapse: collapse;
        }
        
        .products-table th {
            background: #f8fafc;
            padding: 12px 8px;
            text-align: left;
            font-weight: 600;
            color: #475569;
            font-size: 0.85em;
            position: sticky;
            top: 0;
            z-index: 1;
        }
        
        .products-table td {
            padding: 10px 8px;
            border-bottom: 1px solid #e2e8f0;
            font-size: 0.9em;
        }
        
        .products-table tr:hover {
            background: #f8fafc;
        }
        
        .products-table .retail-col {
            background: #dcfce7;
            font-weight: bold;
            color: #166534;
        }
        
        .products-table .actions {
            white-space: nowrap;
        }
        
        .products-table .actions button {
            border: none;
            padding: 6px 10px;
            border-radius: 4px;
            cursor: pointer;
            margin-right: 5px;
            transition: background 0.2s;
        }
        
        .btn-edit {
            background: #3b82f6;
            color: white;
        }
        
        .btn-delete {
            background: #ef4444;
            color: white;
        }
        
        .totals-row {
            background: #f1f5f9 !important;
            font-weight: bold;
        }
        
        .totals-row td {
            border-bottom: none;
        }
        
        .export-buttons {
            display: flex;
            flex-wrap: wrap;
            gap: 10px;
            margin-bottom: 20px;
        }
        
        .export-buttons button {
            padding: 10px 16px;
            border: none;
            border-radius: 6px;
            cursor: pointer;
            font-size: 0.9em;
            transition: background 0.2s;
        }
        
        .btn-csv {
            background: #22c55e;
            color: white;
        }
        
        .btn-catalog-export {
            background: #3b82f6;
            color: white;
        }
        
        .btn-catalog-import {
            background: #8b5cf6;
            color: white;
        }
        
        .btn-catalog-clear {
            background: #ef4444;
            color: white;
        }
        
        .export-hint {
            font-size: 0.8em;
            color: #64748b;
            margin-top: 10px;
        }
        
        .catalog-count {
            font-size: 0.85em;
            color: #64748b;
            margin-bottom: 10px;
            padding: 8px 12px;
            background: #f1f5f9;
            border-radius: 6px;
            display: inline-block;
        }
        
        .modal {
            display: none;
            position: fixed;
            top: 0;
            left: 0;
            width: 100%;
            height: 100%;
            background: rgba(0,0,0,0.5);
            z-index: 1000;
            align-items: center;
            justify-content: center;
        }
        
        .modal.active {
            display: flex;
        }
        
        .modal-content {
            background: white;
            padding: 30px;
            border-radius: 12px;
            width: 90%;
            max-width: 600px;
            max-height: 90vh;
            overflow-y: auto;
        }
        
        .modal-content h3 {
            margin-bottom: 20px;
        }
        
        .modal-buttons {
            display: flex;
            gap: 10px;
            justify-content: flex-end;
            margin-top: 20px;
        }
        
        .btn-cancel {
            background: #94a3b8;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 6px;
            cursor: pointer;
        }
        
        .btn-save {
            background: #22c55e;
            color: white;
            border: none;
            padding: 10px 20px;
            border-radius: 6px;
            cursor: pointer;
        }
        
        @media (max-width: 900px) {
            body {
                flex-direction: column;
            }
            
            .sidebar {
                width: 100%;
                min-width: 100%;
                height: auto;
                max-height: 40vh;
            }
            
            .main {
                height: auto;
                min-height: 60vh;
            }
            
            .invoice-header {
                grid-template-columns: 1fr;
            }
        }
        
        @media (max-width: 600px) {
            .form-grid {
                grid-template-columns: 1fr;
            }
            
            .products-table {
                font-size: 0.8em;
            }
            
            .products-table th, .products-table td {
                padding: 6px 4px;
            }
        }
    </style>
</head>
<body>
    <aside class="sidebar">
        <h2>📦 Накладные</h2>
        <button class="btn-new" onclick="createInvoice()">+ Новая накладная</button>
        
        <div class="invoice-list" id="invoiceList"></div>
        
        <div class="sidebar-footer">
            <button class="btn-export-db" onclick="exportDatabase()">💾 Скинуть всё на флешку</button>
            <button class="btn-import-db" onclick="document.getElementById('importDbFile').click()">📂 Загрузить базу</button>
            <input type="file" id="importDbFile" accept=".json" style="display:none" onchange="importDatabase(this)">
            <div class="db-info">📍 База: invoices.db</div>
        </div>
    </aside>
    
    <main class="main" id="mainContent">
        <div class="empty-state">
            <span>Выберите или создайте накладную</span>
        </div>
    </main>
    
    <div class="modal" id="editModal">
        <div class="modal-content">
            <h3>Редактирование товара</h3>
            <div class="form-grid">
                <div class="form-group">
                    <label>Штрихкод</label>
                    <input type="text" id="editBarcode">
                </div>
                <div class="form-group full-width name-field">
                    <label>Наименование</label>
                    <input type="text" id="editName">
                </div>
                <div class="form-group">
                    <label>Цена</label>
                    <input type="number" step="0.01" id="editPrice" placeholder="0.00">
                </div>
                <div class="form-group">
                    <label>Ед. измерения</label>
                    <select id="editUnit">
                        <option value="шт">шт</option>
                        <option value="кг">кг</option>
                        <option value="л">л</option>
                        <option value="м">м</option>
                        <option value="уп">уп</option>
                    </select>
                </div>
                <div class="form-group">
                    <label>Количество</label>
                    <input type="number" step="0.001" id="editQty" placeholder="1">
                </div>
                <div class="form-group">
                    <label>Сумма НДС</label>
                    <input type="number" step="0.01" id="editVat" placeholder="0.00">
                </div>
                <div class="form-group">
                    <label>Надбавка импортёра %</label>
                    <input type="number" step="0.01" id="editImpMark" placeholder="0">
                </div>
                <div class="form-group">
                    <label>Своя надбавка %</label>
                    <input type="number" step="0.01" id="editOwnMark" placeholder="0">
                </div>
                <div class="form-group retail-field">
                    <label>Розничная цена</label>
                    <input type="text" id="editRetail" readonly>
                </div>
            </div>
            <input type="hidden" id="editProductId">
            <div class="modal-buttons">
                <button class="btn-cancel" onclick="closeModal()">Отмена</button>
                <button class="btn-save" onclick="saveProduct()">Сохранить</button>
            </div>
        </div>
    </div>
    
    <script>
        let currentInvoiceId = null;
        let recognition = null;
        let isRecording = false;
        let saveTimeout = null;
        
        document.addEventListener('DOMContentLoaded', () => {
            loadInvoices();
            initVoice();
            
            document.addEventListener('keydown', (e) => {
                if (e.ctrlKey && e.key === 'Enter') {
                    e.preventDefault();
                    addProduct();
                }
                if (e.key === 'Escape') {
                    closeModal();
                    stopVoice();
                }
            });
        });
        
        async function loadInvoices() {
            const response = await fetch('/api/invoices');
            const invoices = await response.json();
            
            const list = document.getElementById('invoiceList');
            list.innerHTML = invoices.map(inv => `
                <div class="invoice-item ${inv.id === currentInvoiceId ? 'active' : ''}" 
                     onclick="selectInvoice(${inv.id})">
                    <div class="invoice-number">${inv.number || 'Новая накладная'}</div>
                    <div class="invoice-info">${inv.supplier || 'Поставщик не указан'}</div>
                    <div class="invoice-info">${inv.date || 'Дата не указана'} • ${inv.product_count || 0} поз.</div>
                    <button class="delete-btn" onclick="event.stopPropagation(); deleteInvoice(${inv.id})">×</button>
                </div>
            `).join('');
        }
        
        async function createInvoice() {
            const response = await fetch('/api/invoice/create', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({})
            });
            const data = await response.json();
            currentInvoiceId = data.id;
            loadInvoices();
            loadInvoiceContent(data.id);
        }
        
        function selectInvoice(id) {
            currentInvoiceId = id;
            loadInvoices();
            loadInvoiceContent(id);
        }
        
        async function deleteInvoice(id) {
            if (!confirm('Удалить накладную и все её товары?')) return;
            
            await fetch('/api/invoice/delete', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({id})
            });
            
            if (currentInvoiceId === id) {
                currentInvoiceId = null;
                document.getElementById('mainContent').innerHTML = '<div class="empty-state"><span>Выберите или создайте накладную</span></div>';
            }
            loadInvoices();
        }
        
        async function loadInvoiceContent(id) {
            const response = await fetch(`/api/invoice/${id}`);
            const invoice = await response.json();
            
            const catalogResponse = await fetch('/api/catalog/count');
            const catalogData = await catalogResponse.json();
            
            document.getElementById('mainContent').innerHTML = `
                <div class="invoice-header">
                    <div class="form-group">
                        <label>Поставщик</label>
                        <input type="text" id="invSupplier" value="${escapeHtml(invoice.supplier || '')}" 
                               placeholder="Введите название поставщика"
                               oninput="scheduleInvoiceSave()">
                    </div>
                    <div class="form-group">
                        <label>Номер накладной</label>
                        <input type="text" id="invNumber" value="${escapeHtml(invoice.number || '')}"
                               placeholder="Номер документа"
                               oninput="scheduleInvoiceSave()">
                    </div>
                    <div class="form-group">
                        <label>Дата</label>
                        <input type="date" id="invDate" value="${invoice.date || ''}"
                               oninput="scheduleInvoiceSave()">
                    </div>
                </div>
                
                <div class="product-form">
                    <h3>Добавить товар</h3>
                    <div class="form-grid">
                        <div class="form-group">
                            <label>Штрихкод</label>
                            <input type="text" id="barcode" placeholder="Сканируйте или введите"
                                   onkeydown="if(event.key==='Enter'){checkCatalog(); document.getElementById('name').focus();}">
                        </div>
                        <div class="form-group full-width name-field">
                            <label>Наименование</label>
                            <input type="text" id="name" placeholder="Название товара">
                        </div>
                        <div class="form-group">
                            <label>Цена</label>
                            <input type="number" step="0.01" id="price" placeholder="0.00" oninput="calcRetail()">
                        </div>
                        <div class="form-group">
                            <label>Ед. измерения</label>
                            <select id="unit">
                                <option value="шт">шт</option>
                                <option value="кг">кг</option>
                                <option value="л">л</option>
                                <option value="м">м</option>
                                <option value="уп">уп</option>
                            </select>
                        </div>
                        <div class="form-group">
                            <label>Количество</label>
                            <input type="number" step="0.001" id="qty" placeholder="1" oninput="calcRetail()">
                        </div>
                        <div class="form-group">
                            <label>Сумма НДС</label>
                            <input type="number" step="0.01" id="vat" placeholder="0.00" oninput="calcRetail()">
                        </div>
                        <div class="form-group">
                            <label>Надбавка импортёра %</label>
                            <input type="number" step="0.01" id="impMark" placeholder="0" oninput="calcRetail()">
                        </div>
                        <div class="form-group">
                            <label>Своя надбавка %</label>
                            <input type="number" step="0.01" id="ownMark" placeholder="0" oninput="calcRetail()">
                        </div>
                        <div class="form-group retail-field">
                            <label>Розничная цена</label>
                            <input type="text" id="retail" readonly placeholder="0.00">
                        </div>
                    </div>
                    <div class="form-buttons">
                        <button class="btn-add" onclick="addProduct()">✓ Добавить</button>
                        <button class="btn-clear" onclick="clearForm()">✕ Очистить</button>
                        <button class="btn-voice" id="voiceBtn" onclick="toggleVoice()">🎤 Голос</button>
                    </div>
                    <div class="catalog-info" id="catalogInfo"></div>
                </div>
                
                <div class="search-box">
                    <input type="text" id="searchInput" placeholder="🔍 Поиск по штрихкоду или названию..." oninput="loadProducts()">
                </div>
                
                <div class="products-table-container">
                    <div class="products-table-scroll">
                        <table class="products-table">
                            <thead>
                                <tr>
                                    <th>№</th>
                                    <th>Штрихкод</th>
                                    <th>Наименование</th>
                                    <th>Цена</th>
                                    <th>Ед.</th>
                                    <th>Кол-во</th>
                                    <th>Сумма</th>
                                    <th>НДС</th>
                                    <th>Имп.%</th>
                                    <th>Своя%</th>
                                    <th>Розн.</th>
                                    <th>Действия</th>
                                </tr>
                            </thead>
                            <tbody id="productsBody"></tbody>
                        </table>
                    </div>
                    <table class="products-table">
                        <tfoot>
                            <tr class="totals-row">
                                <td colspan="6">ИТОГО:</td>
                                <td id="totalSum">0.00</td>
                                <td id="totalVat">0.00</td>
                                <td colspan="4"></td>
                            </tr>
                        </tfoot>
                    </table>
                </div>
                
                <div class="catalog-count" id="catalogCount">📚 В справочнике: ${catalogData.count} товаров</div>
                
                <div class="export-buttons">
                    <button class="btn-csv" onclick="exportCSV()">📊 Экспорт в CSV</button>
                    <button class="btn-catalog-export" onclick="exportCatalog()">📚 Выгрузить справочник</button>
                    <button class="btn-catalog-import" onclick="document.getElementById('catalogFile').click()">📥 Загрузить справочник</button>
                    <button class="btn-catalog-clear" onclick="clearCatalog()">🗑 Очистить справочник</button>
                    <input type="file" id="catalogFile" accept=".csv,.txt" style="display:none" onchange="importCatalog(this)">
                </div>
                <div class="export-hint">Формат справочника CSV: Штрихкод;Наименование;Ед.изм</div>
            `;
            
            loadProducts();
        }
        
        // Экранирование HTML для безопасного вывода
        function escapeHtml(text) {
            const div = document.createElement('div');
            div.textContent = text;
            return div.innerHTML;
        }
        
        // Отложенное сохранение (чтобы не слать запрос на каждую букву)
        function scheduleInvoiceSave() {
            if (saveTimeout) clearTimeout(saveTimeout);
            saveTimeout = setTimeout(updateInvoice, 500);
        }
        
        async function updateInvoice() {
            if (!currentInvoiceId) return;
            
            const supplier = document.getElementById('invSupplier')?.value || '';
            const number = document.getElementById('invNumber')?.value || '';
            const date = document.getElementById('invDate')?.value || '';
            
            await fetch('/api/invoice/update', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({
                    id: currentInvoiceId,
                    supplier: supplier,
                    number: number,
                    date: date
                })
            });
            loadInvoices();
        }
        
        function calcRetail() {
            const price = parseFloat(document.getElementById('price').value) || 0;
            const qty = parseFloat(document.getElementById('qty').value) || 1;
            const vat = parseFloat(document.getElementById('vat').value) || 0;
            const impMark = parseFloat(document.getElementById('impMark').value) || 0;
            const ownMark = parseFloat(document.getElementById('ownMark').value) || 0;
            
            if (price === 0 && vat === 0) {
                document.getElementById('retail').value = '';
                return;
            }
            
            const base = impMark !== -100 ? price / (1 + impMark / 100) : price;
            const withMarkup = base * (1 + ownMark / 100);
            const vatPerUnit = vat / (qty || 1);
            const retail = withMarkup + vatPerUnit;
            
            document.getElementById('retail').value = retail.toFixed(2);
        }
        
        async function checkCatalog() {
            const barcode = document.getElementById('barcode').value;
            if (!barcode) return;
            
            const response = await fetch(`/api/catalog/barcode/${encodeURIComponent(barcode)}`);
            const data = await response.json();
            
            const info = document.getElementById('catalogInfo');
            if (data.found) {
                document.getElementById('name').value = data.name || '';
                document.getElementById('unit').value = data.unit || 'шт';
                info.className = 'catalog-info found';
                info.textContent = `✓ Товар найден: ${data.name}`;
            } else {
                info.className = 'catalog-info not-found';
                info.textContent = '⚠ Товар не найден в справочнике (будет добавлен при сохранении)';
            }
            
            setTimeout(() => { info.className = 'catalog-info'; }, 4000);
        }
        
        async function addProduct() {
            if (!currentInvoiceId) return;
            
            const data = {
                invoice_id: currentInvoiceId,
                barcode: document.getElementById('barcode').value,
                name: document.getElementById('name').value,
                price: parseFloat(document.getElementById('price').value) || 0,
                unit: document.getElementById('unit').value,
                qty: parseFloat(document.getElementById('qty').value) || 1,
                vat: parseFloat(document.getElementById('vat').value) || 0,
                imp_mark: parseFloat(document.getElementById('impMark').value) || 0,
                own_mark: parseFloat(document.getElementById('ownMark').value) || 0
            };
            
            await fetch('/api/product/add', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(data)
            });
            
            clearForm();
            loadProducts();
            loadInvoices();
            updateCatalogCount();
            document.getElementById('barcode').focus();
        }
        
        async function updateCatalogCount() {
            const response = await fetch('/api/catalog/count');
            const data = await response.json();
            const el = document.getElementById('catalogCount');
            if (el) {
                el.textContent = `📚 В справочнике: ${data.count} товаров`;
            }
        }
        
        function clearForm() {
            document.getElementById('barcode').value = '';
            document.getElementById('name').value = '';
            document.getElementById('price').value = '';
            document.getElementById('unit').value = 'шт';
            document.getElementById('qty').value = '';
            document.getElementById('vat').value = '';
            document.getElementById('impMark').value = '';
            document.getElementById('ownMark').value = '';
            document.getElementById('retail').value = '';
            document.getElementById('catalogInfo').className = 'catalog-info';
        }
        
        async function loadProducts() {
            if (!currentInvoiceId) return;
            
            const search = document.getElementById('searchInput')?.value || '';
            const response = await fetch(`/api/products/${currentInvoiceId}?search=${encodeURIComponent(search)}`);
            const products = await response.json();
            
            let totalSum = 0;
            let totalVat = 0;
            
            document.getElementById('productsBody').innerHTML = products.map((p, i) => {
                const sum = (p.price || 0) * (p.qty || 0);
                totalSum += sum;
                totalVat += p.vat || 0;
                
                return `
                    <tr>
                        <td>${i + 1}</td>
                        <td>${escapeHtml(p.barcode || '')}</td>
                        <td>${escapeHtml(p.name || '')}</td>
                        <td>${(p.price || 0).toFixed(2)}</td>
                        <td>${escapeHtml(p.unit || '')}</td>
                        <td>${p.qty || 0}</td>
                        <td>${sum.toFixed(2)}</td>
                        <td>${(p.vat || 0).toFixed(2)}</td>
                        <td>${p.imp_mark || 0}</td>
                        <td>${p.own_mark || 0}</td>
                        <td class="retail-col">${(p.retail || 0).toFixed(2)}</td>
                        <td class="actions">
                            <button class="btn-edit" onclick="editProduct(${p.id})">✎</button>
                            <button class="btn-delete" onclick="deleteProduct(${p.id})">✕</button>
                        </td>
                    </tr>
                `;
            }).join('');
            
            document.getElementById('totalSum').textContent = totalSum.toFixed(2);
            document.getElementById('totalVat').textContent = totalVat.toFixed(2);
        }
        
        async function editProduct(id) {
            const response = await fetch(`/api/product/${id}`);
            const p = await response.json();
            
            document.getElementById('editProductId').value = p.id;
            document.getElementById('editBarcode').value = p.barcode || '';
            document.getElementById('editName').value = p.name || '';
            document.getElementById('editPrice').value = p.price || '';
            document.getElementById('editUnit').value = p.unit || 'шт';
            document.getElementById('editQty').value = p.qty || '';
            document.getElementById('editVat').value = p.vat || '';
            document.getElementById('editImpMark').value = p.imp_mark || '';
            document.getElementById('editOwnMark').value = p.own_mark || '';
            document.getElementById('editRetail').value = p.retail ? p.retail.toFixed(2) : '';
            
            document.getElementById('editModal').classList.add('active');
            
            ['editPrice', 'editQty', 'editVat', 'editImpMark', 'editOwnMark'].forEach(id => {
                document.getElementById(id).oninput = calcEditRetail;
            });
        }
        
        function calcEditRetail() {
            const price = parseFloat(document.getElementById('editPrice').value) || 0;
            const qty = parseFloat(document.getElementById('editQty').value) || 1;
            const vat = parseFloat(document.getElementById('editVat').value) || 0;
            const impMark = parseFloat(document.getElementById('editImpMark').value) || 0;
            const ownMark = parseFloat(document.getElementById('editOwnMark').value) || 0;
            
            if (price === 0 && vat === 0) {
                document.getElementById('editRetail').value = '';
                return;
            }
            
            const base = impMark !== -100 ? price / (1 + impMark / 100) : price;
            const withMarkup = base * (1 + ownMark / 100);
            const vatPerUnit = vat / (qty || 1);
            const retail = withMarkup + vatPerUnit;
            
            document.getElementById('editRetail').value = retail.toFixed(2);
        }
        
        async function saveProduct() {
            const data = {
                id: parseInt(document.getElementById('editProductId').value),
                barcode: document.getElementById('editBarcode').value,
                name: document.getElementById('editName').value,
                price: parseFloat(document.getElementById('editPrice').value) || 0,
                unit: document.getElementById('editUnit').value,
                qty: parseFloat(document.getElementById('editQty').value) || 1,
                vat: parseFloat(document.getElementById('editVat').value) || 0,
                imp_mark: parseFloat(document.getElementById('editImpMark').value) || 0,
                own_mark: parseFloat(document.getElementById('editOwnMark').value) || 0
            };
            
            await fetch('/api/product/update', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(data)
            });
            
            closeModal();
            loadProducts();
            updateCatalogCount();
        }
        
        async function deleteProduct(id) {
            if (!confirm('Удалить товар?')) return;
            
            await fetch('/api/product/delete', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({id})
            });
            
            loadProducts();
            loadInvoices();
        }
        
        function closeModal() {
            document.getElementById('editModal').classList.remove('active');
        }
        
        async function exportCSV() {
            if (!currentInvoiceId) return;
            
            const invResponse = await fetch(`/api/invoice/${currentInvoiceId}`);
            const invoice = await invResponse.json();
            
            const prodResponse = await fetch(`/api/products/${currentInvoiceId}`);
            const products = await prodResponse.json();
            
            let csv = '\\uFEFF';
            csv += `Накладная;${invoice.number || ''}\\n`;
            csv += `Поставщик;${invoice.supplier || ''}\\n`;
            csv += `Дата;${invoice.date || ''}\\n\\n`;
            csv += 'Штрихкод;Наименование;Цена;Ед.;Кол-во;Сумма;НДС;Имп.%;Своя%;Розн.\\n';
            
            products.forEach(p => {
                const sum = (p.price || 0) * (p.qty || 0);
                csv += `${p.barcode || ''};${p.name || ''};${p.price || 0};${p.unit || ''};${p.qty || 0};${sum.toFixed(2)};${p.vat || 0};${p.imp_mark || 0};${p.own_mark || 0};${p.retail || 0}\\n`;
            });
            
            const blob = new Blob([csv], {type: 'text/csv;charset=utf-8'});
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `nakl_${invoice.number || currentInvoiceId}_${new Date().toISOString().slice(0,10)}.csv`;
            a.click();
        }
        
        async function exportCatalog() {
            const response = await fetch('/api/catalog');
            const items = await response.json();
            
            if (items.length === 0) {
                alert('Справочник пуст! Добавьте товары с штрихкодами.');
                return;
            }
            
            let csv = '\\uFEFFШтрихкод;Наименование;Ед.изм\\n';
            items.forEach(item => {
                csv += `${item.barcode || ''};${item.name || ''};${item.unit || 'шт'}\\n`;
            });
            
            const blob = new Blob([csv], {type: 'text/csv;charset=utf-8'});
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `catalog_${new Date().toISOString().slice(0,10)}.csv`;
            a.click();
            
            alert(`Выгружено ${items.length} товаров`);
        }
        
        async function importCatalog(input) {
            const file = input.files[0];
            if (!file) return;
            
            const text = await file.text();
            const lines = text.split(/\\r?\\n/).filter(l => l.trim());
            
            const items = [];
            for (let i = 1; i < lines.length; i++) {
                const parts = lines[i].split(/[;,]/);
                if (parts.length >= 1 && parts[0].trim()) {
                    items.push({
                        barcode: parts[0].trim(),
                        name: parts[1]?.trim() || '',
                        unit: parts[2]?.trim() || 'шт'
                    });
                }
            }
            
            if (items.length === 0) {
                alert('Не найдено товаров для импорта. Проверьте формат файла.');
                input.value = '';
                return;
            }
            
            await fetch('/api/catalog/import', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({items})
            });
            
            alert(`Загружено ${items.length} товаров в справочник`);
            updateCatalogCount();
            input.value = '';
        }
        
        async function clearCatalog() {
            if (!confirm('Очистить весь справочник товаров?')) return;
            
            await fetch('/api/catalog/clear', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify({})
            });
            
            alert('Справочник очищен');
            updateCatalogCount();
        }
        
        async function exportDatabase() {
            const response = await fetch('/api/export');
            const data = await response.json();
            
            const blob = new Blob([JSON.stringify(data, null, 2)], {type: 'application/json'});
            const url = URL.createObjectURL(blob);
            const a = document.createElement('a');
            a.href = url;
            a.download = `invoices_backup_${new Date().toISOString().slice(0,10)}.json`;
            a.click();
        }
        
        async function importDatabase(input) {
            const file = input.files[0];
            if (!file) return;
            
            const text = await file.text();
            const data = JSON.parse(text);
            
            await fetch('/api/import', {
                method: 'POST',
                headers: {'Content-Type': 'application/json'},
                body: JSON.stringify(data)
            });
            
            alert('База загружена');
            loadInvoices();
            input.value = '';
        }
        
        function initVoice() {
            if ('webkitSpeechRecognition' in window) {
                recognition = new webkitSpeechRecognition();
                recognition.continuous = true;
                recognition.interimResults = false;
                recognition.lang = 'ru-RU';
                
                recognition.onresult = (event) => {
                    const text = event.results[event.results.length - 1][0].transcript.toLowerCase().trim();
                    processVoice(text);
                };
                
                recognition.onerror = () => stopVoice();
                recognition.onend = () => {
                    if (isRecording) recognition.start();
                };
            }
        }
        
        function toggleVoice() {
            if (isRecording) {
                stopVoice();
            } else {
                startVoice();
            }
        }
        
        function startVoice() {
            if (!recognition) {
                alert('Голосовой ввод не поддерживается в этом браузере');
                return;
            }
            isRecording = true;
            recognition.start();
            document.getElementById('voiceBtn')?.classList.add('recording');
        }
        
        function stopVoice() {
            if (!recognition) return;
            isRecording = false;
            recognition.stop();
            document.getElementById('voiceBtn')?.classList.remove('recording');
        }
        
        function processVoice(text) {
            if (/добавить|сохранить|готово/.test(text)) {
                addProduct();
                return;
            }
            if (/очистить|сброс/.test(text)) {
                clearForm();
                return;
            }
            if (/стоп|хватит/.test(text)) {
                stopVoice();
                return;
            }
            
            const patterns = [
                { regex: /штрихкод\\s+(.+)/, field: 'barcode' },
                { regex: /(наименование|название)\\s+(.+)/, field: 'name', group: 2 },
                { regex: /цена\\s+([\\d.,]+)/, field: 'price' },
                { regex: /количество\\s+([\\d.,]+)/, field: 'qty' },
                { regex: /ндс\\s+([\\d.,]+)/, field: 'vat' },
                { regex: /импорт[её]р\\s+([\\d.,]+)/, field: 'impMark' },
                { regex: /(своя|наценка)\\s+([\\d.,]+)/, field: 'ownMark', group: 2 }
            ];
            
            for (const p of patterns) {
                const match = text.match(p.regex);
                if (match) {
                    const value = match[p.group || 1].replace(',', '.');
                    const field = document.getElementById(p.field);
                    if (field) {
                        field.value = value;
                        if (['price', 'qty', 'vat', 'impMark', 'ownMark'].includes(p.field)) {
                            calcRetail();
                        }
                    }
                    break;
                }
            }
        }
    </script>
</body>
</html>
'''

class RequestHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass
    
    def send_json(self, data, status=200):
        self.send_response(status)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Access-Control-Allow-Origin', '*')
        self.end_headers()
        self.wfile.write(json.dumps(data, ensure_ascii=False).encode('utf-8'))
    
    def send_html(self, html):
        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset=utf-8')
        self.end_headers()
        self.wfile.write(html.encode('utf-8'))
    
    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = urllib.parse.parse_qs(parsed.query)
        
        if path == '/':
            self.send_html(HTML_PAGE)
        
        elif path == '/api/invoices':
            conn = get_db()
            invoices = conn.execute('''
                SELECT i.*, COUNT(p.id) as product_count 
                FROM invoices i 
                LEFT JOIN products p ON p.invoice_id = i.id 
                GROUP BY i.id 
                ORDER BY i.id DESC
            ''').fetchall()
            conn.close()
            self.send_json([dict(row) for row in invoices])
        
        elif path.startswith('/api/invoice/'):
            inv_id = int(path.split('/')[-1])
            conn = get_db()
            invoice = conn.execute('SELECT * FROM invoices WHERE id = ?', (inv_id,)).fetchone()
            conn.close()
            self.send_json(dict(invoice) if invoice else {})
        
        elif path.startswith('/api/products/'):
            inv_id = int(path.split('/')[-1])
            search = query.get('search', [''])[0]
            conn = get_db()
            
            if search:
                products = conn.execute('''
                    SELECT * FROM products 
                    WHERE invoice_id = ? AND (
                        barcode LIKE ? OR name LIKE ?
                    )
                    ORDER BY id
                ''', (inv_id, f'%{search}', f'%{search}%')).fetchall()
            else:
                products = conn.execute(
                    'SELECT * FROM products WHERE invoice_id = ? ORDER BY id',
                    (inv_id,)
                ).fetchall()
            
            conn.close()
            self.send_json([dict(row) for row in products])
        
        elif path.startswith('/api/product/'):
            prod_id = int(path.split('/')[-1])
            conn = get_db()
            product = conn.execute('SELECT * FROM products WHERE id = ?', (prod_id,)).fetchone()
            conn.close()
            self.send_json(dict(product) if product else {})
        
        elif path == '/api/catalog':
            conn = get_db()
            items = conn.execute('SELECT * FROM catalog ORDER BY name').fetchall()
            conn.close()
            self.send_json([dict(row) for row in items])
        
        elif path == '/api/catalog/count':
            conn = get_db()
            count = conn.execute('SELECT COUNT(*) as count FROM catalog').fetchone()
            conn.close()
            self.send_json({'count': count['count'] if count else 0})
        
        elif path.startswith('/api/catalog/barcode/'):
            barcode = urllib.parse.unquote(path.split('/')[-1])
            conn = get_db()
            item = conn.execute(
                'SELECT * FROM catalog WHERE barcode = ?',
                (barcode,)
            ).fetchone()
            conn.close()
            
            if item:
                self.send_json({'found': True, 'name': item['name'], 'unit': item['unit']})
            else:
                self.send_json({'found': False})
        
        elif path == '/api/export':
            conn = get_db()
            invoices = conn.execute('SELECT * FROM invoices ORDER BY id').fetchall()
            result = {'invoices': [], 'catalog': []}
            
            for inv in invoices:
                inv_dict = dict(inv)
                products = conn.execute(
                    'SELECT * FROM products WHERE invoice_id = ?',
                    (inv['id'],)
                ).fetchall()
                inv_dict['products'] = [dict(p) for p in products]
                result['invoices'].append(inv_dict)
            
            catalog = conn.execute('SELECT barcode, name, unit FROM catalog').fetchall()
            result['catalog'] = [dict(c) for c in catalog]
            
            conn.close()
            self.send_json(result)
        
        else:
            self.send_response(404)
            self.end_headers()
    
    def do_POST(self):
        content_length = int(self.headers.get('Content-Length', 0))
        body = self.rfile.read(content_length).decode('utf-8')
        data = json.loads(body) if body else {}
        
        path = self.path
        
        if path == '/api/invoice/create':
            conn = get_db()
            cursor = conn.execute(
                'INSERT INTO invoices (supplier, number, date) VALUES (?, ?, ?)',
                ('', '', '')
            )
            inv_id = cursor.lastrowid
            conn.commit()
            conn.close()
            self.send_json({'id': inv_id})
        
        elif path == '/api/invoice/update':
            conn = get_db()
            conn.execute(
                'UPDATE invoices SET supplier = ?, number = ?, date = ? WHERE id = ?',
                (data.get('supplier', ''), data.get('number', ''), data.get('date', ''), data['id'])
            )
            conn.commit()
            conn.close()
            self.send_json({'success': True})
        
        elif path == '/api/invoice/delete':
            conn = get_db()
            conn.execute('DELETE FROM products WHERE invoice_id = ?', (data['id'],))
            conn.execute('DELETE FROM invoices WHERE id = ?', (data['id'],))
            conn.commit()
            conn.close()
            self.send_json({'success': True})
        
        elif path == '/api/product/add':
            retail = calculate_retail(
                data.get('price', 0),
                data.get('qty', 1),
                data.get('vat', 0),
                data.get('imp_mark', 0),
                data.get('own_mark', 0)
            )
            
            conn = get_db()
            conn.execute('''
                INSERT INTO products (invoice_id, barcode, name, price, unit, qty, vat, imp_mark, own_mark, retail)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ''', (
                data['invoice_id'],
                data.get('barcode', ''),
                data.get('name', ''),
                data.get('price', 0),
                data.get('unit', 'шт'),
                data.get('qty', 1) if data.get('qty') else 1,
                data.get('vat', 0),
                data.get('imp_mark', 0),
                data.get('own_mark', 0),
                retail
            ))
            
            add_to_catalog(conn, data.get('barcode', ''), data.get('name', ''), data.get('unit', 'шт'))
            
            conn.commit()
            conn.close()
            self.send_json({'success': True})
        
        elif path == '/api/product/update':
            retail = calculate_retail(
                data.get('price', 0),
                data.get('qty', 1),
                data.get('vat', 0),
                data.get('imp_mark', 0),
                data.get('own_mark', 0)
            )
            
            conn = get_db()
            conn.execute('''
                UPDATE products SET barcode = ?, name = ?, price = ?, unit = ?, 
                qty = ?, vat = ?, imp_mark = ?, own_mark = ?, retail = ?
                WHERE id = ?
            ''', (
                data.get('barcode', ''),
                data.get('name', ''),
                data.get('price', 0),
                data.get('unit', 'шт'),
                data.get('qty', 1) if data.get('qty') else 1,
                data.get('vat', 0),
                data.get('imp_mark', 0),
                data.get('own_mark', 0),
                retail,
                data['id']
            ))
            
            add_to_catalog(conn, data.get('barcode', ''), data.get('name', ''), data.get('unit', 'шт'))
            
            conn.commit()
            conn.close()
            self.send_json({'success': True})
        
        elif path == '/api/product/delete':
            conn = get_db()
            conn.execute('DELETE FROM products WHERE id = ?', (data['id'],))
            conn.commit()
            conn.close()
            self.send_json({'success': True})
        
        elif path == '/api/import':
            conn = get_db()
            
            for inv in data.get('invoices', []):
                cursor = conn.execute(
                    'INSERT INTO invoices (supplier, number, date) VALUES (?, ?, ?)',
                    (inv.get('supplier', ''), inv.get('number', ''), inv.get('date', ''))
                )
                new_inv_id = cursor.lastrowid
                
                for prod in inv.get('products', []):
                    retail = calculate_retail(
                        prod.get('price', 0),
                        prod.get('qty', 1),
                        prod.get('vat', 0),
                        prod.get('imp_mark', 0),
                        prod.get('own_mark', 0)
                    )
                    conn.execute('''
                        INSERT INTO products (invoice_id, barcode, name, price, unit, qty, vat, imp_mark, own_mark, retail)
                        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ''', (
                        new_inv_id,
                        prod.get('barcode', ''),
                        prod.get('name', ''),
                        prod.get('price', 0),
                        prod.get('unit', 'шт'),
                        prod.get('qty', 1),
                        prod.get('vat', 0),
                        prod.get('imp_mark', 0),
                        prod.get('own_mark', 0),
                        retail
                    ))
                    
                    add_to_catalog(conn, prod.get('barcode', ''), prod.get('name', ''), prod.get('unit', 'шт'))
            
            for item in data.get('catalog', []):
                add_to_catalog(conn, item.get('barcode', ''), item.get('name', ''), item.get('unit', 'шт'))
            
            conn.commit()
            conn.close()
            self.send_json({'success': True})
        
        elif path == '/api/catalog/import':
            conn = get_db()
            count = 0
            for item in data.get('items', []):
                if item.get('barcode'):
                    add_to_catalog(conn, item.get('barcode', ''), item.get('name', ''), item.get('unit', 'шт'))
                    count += 1
            conn.commit()
            conn.close()
            self.send_json({'success': True, 'count': count})
        
        elif path == '/api/catalog/clear':
            conn = get_db()
            conn.execute('DELETE FROM catalog')
            conn.commit()
            conn.close()
            self.send_json({'success': True})
        
        else:
            self.send_response(404)
            self.end_headers()
    
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header('Access-Control-Allow-Origin', '*')
        self.send_header('Access-Control-Allow-Methods', 'GET, POST, OPTIONS')
        self.send_header('Access-Control-Allow-Headers', 'Content-Type')
        self.end_headers()


def main():
    init_db()
    
    print(f'''
╔══════════════════════════════════════════════════════╗
║     📦 Учёт товаров по накладным v1.2                ║
║                                                      ║
║     Сервер запущен: http://localhost:{PORT}            ║
║     База данных: {os.path.basename(DB_FILE):<30}    ║
║                                                      ║
║     Для остановки нажмите Ctrl+C                     ║
╚══════════════════════════════════════════════════════╝
''')
    
    webbrowser.open(f'http://localhost:{PORT}')
    
    with socketserver.TCPServer(("", PORT), RequestHandler) as httpd:
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nСервер остановлен")


if __name__ == '__main__':
    main()
