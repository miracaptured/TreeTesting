import { Component, EventEmitter, Input, OnInit, Output } from '@angular/core';
import { MatDialog } from '@angular/material/dialog';
import { Task } from 'src/app/models/task';
import { TreeFileReader } from 'src/app/utils/tree-file-reader';


@Component({
  selector: 'app-new-tree-task',
  templateUrl: './new-tree-task.component.html',
  styleUrls: ['./new-tree-task.component.scss'],
})
export class NewTreeTaskComponent implements OnInit {
  @Input()
  task: Task;
  fileName: string;

  @Input()
  editOnly: boolean;
  
  @Output() taskChange = new EventEmitter();

  changeTask() {
    this.taskChange.emit(this.task);
  }

  constructor(public dialog: MatDialog) {
  }

  ngOnInit(): void {
    if (!this.editOnly) {
      this.task.tree.initialize();
    }
  }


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
      if (!['json', 'xlsx'].includes(ext)) throw new Error('Выберите JSON или XLSX.');
      const tree = ext === 'json' ? TreeFileReader.readJSON(await file.text())
        : TreeFileReader.readXLSX(await file.arrayBuffer());
      if (version !== this.readVersion) return;
      this.task.tree.initialize(tree);
      this.task.trueRoute = [];
      this.fileName = file.name;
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
    link.href = '/assets/file-templates/tree_template.xlsx';
    link.download = 'tree_template.xlsx';
    document.body.appendChild(link);
    link.click();
    link.remove();
  }
}
