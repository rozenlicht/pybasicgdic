function [Selection, Ok] = listdlgjn(Prompt,Title,List,SelMode,Position) %#ok<INUSD>
a = bgdic_queue('pop','listdlgjn');
Selection = a;
Ok = ~isempty(a);
end
