import { BasicColumn } from '@/components/Table';

import {formatToDateTime} from '@/utils/dateUtil';

export function getColumns(): BasicColumn[] {
  return [
    {
      dataIndex: 'symbol',
      title: '操作类型',
    },
    {
      dataIndex: 'symbol',
      title: '切断产品',
    },
    {
      dataIndex: 'symbol',
      title: '操作IP',
    },
    {
      dataIndex: 'symbol',
      title: '操作时间',
      customRender: ({ text }) => (text ? formatToDateTime(text) : '- -'),
    },
    {
      dataIndex: 'symbol',
      title: '操作人',
    },
  ];
}
