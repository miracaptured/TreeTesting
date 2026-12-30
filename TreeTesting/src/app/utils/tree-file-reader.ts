import * as XLSX from 'xlsx';

export class TreeFileReader {
    static readJSON(text: string) {
        const tree = JSON.parse(text);
        const validate = (node, path: string) => {
            if (!node || typeof node !== 'object' || Array.isArray(node)) {
                throw new Error(path + ' — используйте объект с названиями пунктов.');
            }
            for (const key of Object.keys(node)) {
                if (!key.trim() || key === '__proto__') throw new Error(path + ' — проверьте название пункта.');
                if (node[key] !== null) validate(node[key], path + ' → ' + key);
            }
        };
        validate(tree, 'Дерево');
        if (!Object.keys(tree).length) throw new Error('Добавьте хотя бы один пункт.');
        return tree;
    }

    static rows(data: ArrayBuffer, extension: string) {
        const bytes = new Uint8Array(data);
        if (extension === 'xlsx' && (bytes[0] !== 80 || bytes[1] !== 75)) {
            throw new Error('Сохраните таблицу в формате XLSX.');
        }
        const book = extension === 'csv'
            ? XLSX.read(new TextDecoder('utf-8', {fatal: true}).decode(bytes), {type: 'string', raw: true})
            : XLSX.read(data, {type: 'array', raw: true});
        const sheet = book.Sheets[book.SheetNames[0]];
        if (!sheet) throw new Error('Добавьте лист с данными.');
        return XLSX.utils.sheet_to_json<any[]>(sheet, {header: 1, defval: null, raw: false});
    }

    static readXLSX(data: ArrayBuffer) {
        const root = Object.create(null);
        const parents = [root];
        this.rows(data, 'xlsx').forEach((row, index) => {
            const levels = row.map((v, i) => String(v ?? '').trim() ? i : -1).filter(i => i >= 0);
            if (!levels.length) return;
            const level = levels[0];
            const label = String(row[level]);
            const parent = parents[level];
            const where = 'Первый лист, строка ' + (index + 1) + '. ';
            if (levels.length !== 1 || !parent) throw new Error(where + 'Укажите один пункт без пропуска уровня.');
            if (label === '__proto__' || Object.hasOwnProperty.call(parent, label)) {
                throw new Error(where + 'Проверьте название и повторы в разделе.');
            }
            parents.length = level + 1;
            parent[label] = Object.create(null);
            parents.push(parent[label]);
        });
        if (!Object.keys(root).length) throw new Error('Добавьте хотя бы один пункт на первый лист.');
        return root;
    }
}
