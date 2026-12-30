import { Component, EventEmitter, Input, OnInit, Output } from '@angular/core';
import { Task } from 'src/app/models/task';
import { CardSortType } from 'src/app/models/card-sort-type';
import { TreeFileReader } from 'src/app/utils/tree-file-reader';



@Component({
  selector: 'app-new-cardsort-task',
  templateUrl: './new-cardsort-task.component.html',
  styleUrls: ['./new-cardsort-task.component.scss']
})
export class NewCardsortTaskComponent implements OnInit {
  @Input()
  task: Task;

  @Input()
  editOnly: boolean;

  @Output() taskChange = new EventEmitter();

  changeTask() {
    this.taskChange.emit(this.task);
  }
  
  categoryName: string;
  CardSortType = CardSortType;

  constructor() {
  }

  ngOnInit(): void {
  }

  addCategory() {
    this.task.cardSortCategories.push(`category${this.task.cardSortCategories.length+1}`);
    this.changeTask();
  }

  addValue() {
    this.task.cardSortValues.push(`card${this.task.cardSortValues.length+1}`);
    this.changeTask();
  }

  trackByFn(index, item) {
    return index;
  }

  removeCategory(index) {
    this.task.cardSortCategories.splice(index, 1);
    this.changeTask();
  }

  removeValue(index) {
    this.task.cardSortValues.splice(index, 1);
    this.changeTask();
  }

  isCardSortTypeOpen = () => this.task.cardSortType === CardSortType.Open;

  importError = '';
  private readVersion = 0;

  async onFileSelected(event: Event) {
    const file = (event.target as HTMLInputElement).files?.[0];
    if (!file) return;
    const version = ++this.readVersion;
    this.importError = '';
    try {
      if (!file.size) throw new Error('Файл пуст. Выберите файл с данными.');
      const ext = file.name.split('.').pop()?.toLowerCase();
      if (!['xlsx', 'xls', 'csv'].includes(ext)) throw new Error('Выберите XLSX, XLS или CSV.');
      const rows = TreeFileReader.rows(await file.arrayBuffer(), ext);
      if (version !== this.readVersion) return;
      const values: string[] = [];
      const categories: string[] = [];
      rows.slice(1).forEach((row, i) => {
        if (row.slice(2).some(v => String(v ?? '').trim())) {
          throw new Error('Первый лист, строка ' + (i + 2) + '. Оставьте два столбца по шаблону.');
        }
        if (String(row[0] ?? '').trim()) values.push(String(row[0]));
        if (String(row[1] ?? '').trim()) categories.push(String(row[1]));
      });
      if (!values.length) throw new Error('Добавьте карточки под заголовком первого столбца.');
      this.task.cardSortValues = values;
      this.task.cardSortCategories = categories;
      this.changeTask();
    } catch (error) {
      if (version !== this.readVersion) return;
      this.importError = file.name + ' — ' + (error instanceof Error && !(error instanceof SyntaxError)
        ? error.message : 'Проверьте формат и структуру файла.');
    }
  }

  downloadTemplate() {
    let link = document.createElement('a');
    link.setAttribute('type', 'hidden');
    link.href = '/assets/file-templates/cardsort_template.xlsx';
    link.download = 'cardsort_template.xlsx';
    document.body.appendChild(link);
    link.click();
    link.remove();
  }
}
