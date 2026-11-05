function [out1,out2,out3] = ginputjn(arg1) %#ok<INUSD>
a = bgdic_queue('pop','ginputjn');
if nargout <= 1
    out1 = a(:,1:2);
else
    out1 = a(:,1);
    out2 = a(:,2);
    if size(a,2) >= 3
        out3 = a(:,3);
    else
        out3 = ones(size(a,1),1);
    end
end
end
