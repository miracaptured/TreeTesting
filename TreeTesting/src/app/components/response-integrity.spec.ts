import { AnswersTableComponent } from './analytics/answers-table/answers-table.component';
import { TreeEditComponent } from './tree/tree-edit/tree-edit.component';
import { Board } from '../models/board';
import { Column } from '../models/column';
import { FlatNode } from '../models/node';

describe('Response integrity', () => {
  it('keeps the last category and excludes only the unassigned column', () => {
    const table = new AnswersTableComponent();
    const board = new Board([new Column('values', ['A']), new Column('One', ['B'])]);
    expect(table.getStringBoardView(board)).toBe('One: B');
    board.columns.push(new Column('Two', ['C', 'D']));
    expect(table.getStringBoardView(board)).toBe('One: B\nTwo: C, D');
  });

  it('does not erase a confirmed route on a repeated confirmation', () => {
    const tree = new TreeEditComponent(null!);
    const leaf = new FlatNode();
    const trace = tree.clickTrace;
    tree.localClickTrace.push('A', 'B');
    tree.setDestination(leaf);
    tree.setDestination(leaf);
    expect(trace).toEqual(['A', 'B']);
    tree.localClickTrace.push('A', 'C');
    tree.setDestination(new FlatNode());
    expect(trace).toEqual(['A', 'B', 'A', 'C']);
  });
});
